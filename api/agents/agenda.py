"""Agenda agent: drafts a personalized first-meeting agenda for an approved
mentor/mentee pair, grounded only in their stated profiles and goals.

Tools: get_pair_context, send_email (via notify/). Never emails unless
dry_run=False is explicitly passed by the caller.
"""

import json
import re
from dataclasses import dataclass

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from agents.matcher import ProfileSnapshot, get_profile
from llm.client import LLMClient, get_client
from models import AgentName, AgentRun, Interaction, InteractionType, Pair, User
from notify import send_email

_SYSTEM_PROMPT = """You are drafting a first-meeting agenda for a mentor and mentee in a \
university engineering scholars mentorship program. Ground every item in the mentee's \
stated goals and both people's interests/bios as given — never invent facts not present \
in the profiles.

Respond with ONLY a JSON object with exactly these keys:
- "opening": a 1-2 sentence icebreaker referencing something specific and shared \
between the two profiles
- "talking_points": an array of 3-5 discussion topic strings, each grounded in the \
mentee's stated goals
- "action_items": an array of 2-3 concrete next-step strings for after the meeting
No prose before or after the JSON."""

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


class PairContext(BaseModel):
    pair_id: int
    mentor: ProfileSnapshot
    mentee: ProfileSnapshot
    mentor_email: str
    mentee_email: str
    match_rationale: str


class Agenda(BaseModel):
    opening: str
    talking_points: list[str] = Field(min_length=1)
    action_items: list[str] = Field(min_length=1)


@dataclass
class LLMUsage:
    input_tokens: int
    output_tokens: int
    latency_ms: int

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass
class AgendaRunResult:
    pair_id: int
    dry_run: bool
    agenda: Agenda
    emailed: bool


def get_pair_context(db: Session, pair_id: int) -> PairContext:
    pair = db.query(Pair).filter(Pair.id == pair_id).first()
    if pair is None:
        raise ValueError(f"Pair {pair_id} not found")

    mentor_user = db.query(User).filter(User.id == pair.mentor_id).first()
    mentee_user = db.query(User).filter(User.id == pair.mentee_id).first()
    if mentor_user is None or mentee_user is None:
        raise ValueError(f"Pair {pair_id} references a missing user")

    return PairContext(
        pair_id=pair.id,
        mentor=get_profile(db, pair.mentor_id),
        mentee=get_profile(db, pair.mentee_id),
        mentor_email=mentor_user.email,
        mentee_email=mentee_user.email,
        match_rationale=pair.match_rationale,
    )


def _build_prompt(context: PairContext) -> str:
    payload = {
        "match_rationale": context.match_rationale,
        "mentor": {
            "name": context.mentor.name,
            "interests": context.mentor.interests,
            "goals": context.mentor.goals,
            "major": context.mentor.major,
            "year": context.mentor.year,
            "bio": context.mentor.bio,
        },
        "mentee": {
            "name": context.mentee.name,
            "interests": context.mentee.interests,
            "goals": context.mentee.goals,
            "major": context.mentee.major,
            "year": context.mentee.year,
            "bio": context.mentee.bio,
        },
    }
    return json.dumps(payload, indent=2)


def _parse_agenda(text: str) -> Agenda:
    cleaned = _FENCE_RE.sub("", text.strip()).strip()
    try:
        raw = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise ValueError(f"Agenda LLM did not return valid JSON: {text[:500]!r}") from e
    return Agenda(**raw)


def generate_agenda(
    context: PairContext, client: LLMClient | None = None
) -> tuple[Agenda, LLMUsage]:
    client = client or get_client()
    result = client.complete(
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": _build_prompt(context)}],
        max_tokens=800,
    )
    agenda = _parse_agenda(result.text)
    usage = LLMUsage(
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        latency_ms=result.latency_ms,
    )
    return agenda, usage


def _render_email_body(agenda: Agenda) -> str:
    lines = [
        agenda.opening,
        "",
        "Suggested talking points:",
        *[f"- {t}" for t in agenda.talking_points],
        "",
        "Action items:",
        *[f"- {a}" for a in agenda.action_items],
    ]
    return "\n".join(lines)


def run_agenda_agent(
    db: Session, *, pair_id: int, dry_run: bool = True, client: LLMClient | None = None
) -> AgendaRunResult:
    context = get_pair_context(db, pair_id)
    agenda, usage = generate_agenda(context, client=client)

    emailed = False
    if not dry_run:
        subject = f"Your first MatchPoint meeting: {context.mentor.name} & {context.mentee.name}"
        body = _render_email_body(agenda)
        send_email(context.mentor_email, subject, body)
        send_email(context.mentee_email, subject, body)
        db.add(
            Interaction(
                pair_id=pair_id,
                type=InteractionType.agenda_sent,
                payload={"subject": subject, "body": body, "agenda": agenda.model_dump()},
            )
        )
        emailed = True

    db.add(
        AgentRun(
            agent=AgentName.agenda,
            input={"pair_id": pair_id},
            output={"agenda": agenda.model_dump(), "emailed": emailed},
            tokens=usage.total_tokens,
            latency_ms=usage.latency_ms,
        )
    )
    db.commit()

    return AgendaRunResult(pair_id=pair_id, dry_run=dry_run, agenda=agenda, emailed=emailed)
