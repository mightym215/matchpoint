"""Nudge agent: finds mentor/mentee pairs that have gone quiet and drafts a
check-in message grounded in their actual interaction history.

Tools: get_stale_pairs, get_interaction_history, send_email (via notify/).
Meant to run on a schedule (see .github/workflows/nudge-cron.yml) hitting
POST /agents/nudge/run. The agent itself never emails anyone: with
dry_run=False it saves each draft for a coordinator, who sends or dismisses it
from the dashboard (send_check_in and dismiss_check_in below).
"""

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy.orm import Session

from agents.agenda import PairContext, get_pair_context
from llm.client import LLMClient, LLMUsage, get_client, parse_json_response
from models import (
    AgentName,
    AgentRun,
    CheckIn,
    CheckInStatus,
    Interaction,
    InteractionType,
    Pair,
    PairStatus,
    utcnow,
)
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
    queued: bool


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
    none, no time since creation) in the last `days` days. Pairs with a draft
    already waiting, or one dismissed inside that window, are left alone."""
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
        if _as_utc(last_activity) >= cutoff:
            continue
        last_draft = (
            db.query(CheckIn)
            .filter(CheckIn.pair_id == pair.id)
            .order_by(CheckIn.created_at.desc(), CheckIn.id.desc())
            .first()
        )
        if last_draft and (
            last_draft.status == CheckInStatus.waiting
            or _as_utc(last_draft.decided_at or last_draft.created_at) >= cutoff
        ):
            continue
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
                    output={"error": str(err)[:500], "queued": False},
                )
            )
            db.commit()
            continue

        if not dry_run:
            db.add(CheckIn(pair_id=pair.id, subject=draft.subject, body=draft.body))
        db.add(
            AgentRun(
                agent=AgentName.nudge,
                input={"pair_id": pair.id, "days": days},
                output={"subject": draft.subject, "body": draft.body, "queued": not dry_run},
                tokens=usage.total_tokens,
                latency_ms=usage.latency_ms,
            )
        )
        # Save each pair on its own, so a failure later in the run can't undo it.
        db.commit()

        results.append(
            NudgeResult(
                pair_id=pair.id,
                dry_run=dry_run,
                subject=draft.subject,
                body=draft.body,
                queued=not dry_run,
            )
        )

    return NudgeRunResult(dry_run=dry_run, nudges=results)


def _decide(db: Session, check_in_id: int, status: CheckInStatus, coordinator_id: int) -> CheckIn:
    """Move a waiting check-in to its final state. The status is part of the
    update itself, so two clicks at once can't both win."""
    changed = (
        db.query(CheckIn)
        .filter(CheckIn.id == check_in_id, CheckIn.status == CheckInStatus.waiting)
        .update({"status": status, "decided_at": utcnow(), "decided_by": coordinator_id})
    )
    check_in = db.query(CheckIn).filter(CheckIn.id == check_in_id).first()
    if check_in is None:
        raise LookupError("Check-in not found")
    if not changed:
        raise ValueError(f"This check-in was already {check_in.status.value}")
    return check_in


def send_check_in(db: Session, check_in_id: int, coordinator_id: int) -> CheckIn:
    """Email a drafted check-in to both people. Only a coordinator gets here."""
    check_in = _decide(db, check_in_id, CheckInStatus.sent, coordinator_id)
    context = get_pair_context(db, check_in.pair_id)
    db.add(
        Interaction(
            pair_id=check_in.pair_id,
            type=InteractionType.nudge_sent,
            payload={"subject": check_in.subject, "body": check_in.body},
        )
    )
    db.query(Pair).filter(Pair.id == check_in.pair_id).update({"status": PairStatus.stale})
    # Save before sending: a mail failure should never lead to a second email.
    db.commit()
    send_email(context.mentor_email, check_in.subject, check_in.body)
    send_email(context.mentee_email, check_in.subject, check_in.body)
    return check_in


def dismiss_check_in(db: Session, check_in_id: int, coordinator_id: int) -> CheckIn:
    check_in = _decide(db, check_in_id, CheckInStatus.dismissed, coordinator_id)
    db.commit()
    return check_in
