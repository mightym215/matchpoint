"""Nudge agent: finds mentor/mentee pairs that have gone quiet and drafts a
check-in message grounded in their actual interaction history.

Tools: get_stale_pairs, get_interaction_history, send_email (via notify/).
Meant to run on a schedule (see .github/workflows/nudge-cron.yml) hitting
POST /agents/nudge/run. Never emails, logs an interaction, or marks a pair
stale unless dry_run=False is explicitly passed by the caller.
"""

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy.orm import Session

from agents.agenda import PairContext, get_pair_context
from llm.client import LLMClient, LLMUsage, get_client, parse_json_response
from models import AgentName, AgentRun, Interaction, InteractionType, Pair, PairStatus, utcnow
from notify import send_email
from notify.guard import PlainText

logger = logging.getLogger("matchpoint.nudge")

_SYSTEM_PROMPT = """You are drafting a brief check-in email for a mentor/mentee pair in a \
university engineering scholars mentorship program whose pairing has gone quiet. Ground the \
message only in the facts given: the match rationale and their actual interaction history (or \
its absence) — never invent meetings, messages, or facts not present.

Respond with ONLY a JSON object with exactly these keys:
- "subject": a short, friendly email subject line
- "body": a 2-4 sentence check-in message encouraging them to schedule or continue meeting
No prose before or after the JSON."""


class NudgeDraft(BaseModel):
    subject: PlainText
    body: PlainText


@dataclass
class NudgeResult:
    pair_id: int
    dry_run: bool
    subject: str
    body: str
    emailed: bool


@dataclass
class NudgeRunResult:
    dry_run: bool
    nudges: list[NudgeResult]


def _as_utc(dt: datetime) -> datetime:
    """SQLite drops tzinfo on read-back even for timezone-aware columns;
    Postgres doesn't. Normalize so the comparison below works on both."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def get_stale_pairs(db: Session, days: int = 30) -> list[Pair]:
    """Pairs in accepted/active status with no logged interaction (or, if
    none, no time since creation) in the last `days` days."""
    cutoff = utcnow() - timedelta(days=days)
    candidates = (
        db.query(Pair).filter(Pair.status.in_([PairStatus.accepted, PairStatus.active])).all()
    )

    stale = []
    for pair in candidates:
        last_interaction = (
            db.query(Interaction)
            .filter(Interaction.pair_id == pair.id)
            .order_by(Interaction.created_at.desc())
            .first()
        )
        last_activity = last_interaction.created_at if last_interaction else pair.created_at
        if _as_utc(last_activity) < cutoff:
            stale.append(pair)
    return stale


def get_interaction_history(db: Session, pair_id: int) -> list[Interaction]:
    return (
        db.query(Interaction)
        .filter(Interaction.pair_id == pair_id)
        .order_by(Interaction.created_at)
        .all()
    )


def _build_prompt(context: PairContext, history: list[Interaction]) -> str:
    payload = {
        "match_rationale": context.match_rationale,
        "mentor_name": context.mentor.name,
        "mentee_name": context.mentee.name,
        "interaction_history": [
            {"type": i.type.value, "created_at": i.created_at.isoformat()} for i in history
        ],
    }
    return json.dumps(payload, indent=2)


def generate_nudge(
    context: PairContext, history: list[Interaction], client: LLMClient | None = None
) -> tuple[NudgeDraft, LLMUsage]:
    client = client or get_client()
    result = client.complete(
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": _build_prompt(context, history)}],
        max_tokens=400,
    )
    draft = NudgeDraft.model_validate(parse_json_response(result.text))
    usage = LLMUsage(
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        latency_ms=result.latency_ms,
    )
    return draft, usage


def run_nudge_agent(
    db: Session, *, days: int = 30, dry_run: bool = True, client: LLMClient | None = None
) -> NudgeRunResult:
    stale_pairs = get_stale_pairs(db, days=days)
    results = []

    for pair in stale_pairs:
        context = get_pair_context(db, pair.id)
        history = get_interaction_history(db, pair.id)
        try:
            draft, usage = generate_nudge(context, history, client=client)
        except ValueError as err:
            # One unusable draft must not cost every other pair their check-in.
            logger.warning("Skipped nudge for pair %s: %s", pair.id, err)
            db.add(
                AgentRun(
                    agent=AgentName.nudge,
                    input={"pair_id": pair.id, "days": days},
                    output={"error": str(err)[:500], "emailed": False},
                )
            )
            db.commit()
            continue

        if not dry_run:
            db.add(
                Interaction(
                    pair_id=pair.id,
                    type=InteractionType.nudge_sent,
                    payload={"subject": draft.subject, "body": draft.body},
                )
            )
            pair.status = PairStatus.stale
        db.add(
            AgentRun(
                agent=AgentName.nudge,
                input={"pair_id": pair.id, "days": days},
                output={"subject": draft.subject, "body": draft.body, "emailed": not dry_run},
                tokens=usage.total_tokens,
                latency_ms=usage.latency_ms,
            )
        )
        # Save before sending. If anything later in this run fails, tomorrow's run
        # still knows this pair was contacted and won't email them again.
        db.commit()

        if not dry_run:
            send_email(context.mentor_email, draft.subject, draft.body)
            send_email(context.mentee_email, draft.subject, draft.body)

        results.append(
            NudgeResult(
                pair_id=pair.id,
                dry_run=dry_run,
                subject=draft.subject,
                body=draft.body,
                emailed=not dry_run,
            )
        )

    return NudgeRunResult(dry_run=dry_run, nudges=results)
