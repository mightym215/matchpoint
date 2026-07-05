"""Orchestrator: the single entry point API routes call into. It dispatches
to the three specialist agents (matcher, agenda, nudge) — each of which owns
its own tool definitions, prompt, and LLM calls — rather than routes reaching
into agent internals directly. Adding a fourth agent means adding one
dispatch function here, not touching route handlers.
"""

from sqlalchemy.orm import Session

from agents.agenda import AgendaRunResult, run_agenda_agent
from agents.matcher import MatcherRunResult, run_matcher
from agents.nudge import NudgeRunResult, run_nudge_agent
from llm.client import LLMClient


def dispatch_match(
    db: Session, *, dry_run: bool = True, client: LLMClient | None = None
) -> MatcherRunResult:
    return run_matcher(db, dry_run=dry_run, client=client)


def dispatch_agenda(
    db: Session, *, pair_id: int, dry_run: bool = True, client: LLMClient | None = None
) -> AgendaRunResult:
    return run_agenda_agent(db, pair_id=pair_id, dry_run=dry_run, client=client)


def dispatch_nudge(
    db: Session, *, days: int = 30, dry_run: bool = True, client: LLMClient | None = None
) -> NudgeRunResult:
    return run_nudge_agent(db, days=days, dry_run=dry_run, client=client)
