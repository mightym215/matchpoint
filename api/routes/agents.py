from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from agents.orchestrator import dispatch_match, dispatch_nudge
from db import get_db
from deps import require_coordinator, require_cron_or_coordinator
from models import User
from schemas import (
    MatchRunRequest,
    MatchRunResponse,
    NudgeResultResponse,
    NudgeRunRequest,
    NudgeRunResponse,
    ProposedPairResponse,
)

router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("/match/run", response_model=MatchRunResponse)
def run_match(
    body: MatchRunRequest,
    db: Session = Depends(get_db),
    coordinator: User = Depends(require_coordinator),
) -> MatchRunResponse:
    result = dispatch_match(db, dry_run=body.dry_run)
    return MatchRunResponse(
        dry_run=result.dry_run,
        proposed_pairs=[
            ProposedPairResponse(
                pair_id=p.pair_id,
                mentor_id=p.mentor_id,
                mentee_id=p.mentee_id,
                score=p.score,
                rationale=p.rationale,
            )
            for p in result.proposals
        ],
    )


@router.post("/nudge/run", response_model=NudgeRunResponse)
def run_nudge(
    body: NudgeRunRequest,
    db: Session = Depends(get_db),
    _: None = Depends(require_cron_or_coordinator),
) -> NudgeRunResponse:
    result = dispatch_nudge(db, days=body.days, dry_run=body.dry_run)
    return NudgeRunResponse(
        dry_run=result.dry_run,
        nudges=[
            NudgeResultResponse(
                pair_id=n.pair_id, subject=n.subject, body=n.body, emailed=n.emailed
            )
            for n in result.nudges
        ],
    )
