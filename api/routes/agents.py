from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from agents.matcher import run_matcher
from db import get_db
from deps import require_coordinator
from models import User
from schemas import MatchRunRequest, MatchRunResponse, ProposedPairResponse

router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("/match/run", response_model=MatchRunResponse)
def run_match(
    body: MatchRunRequest,
    db: Session = Depends(get_db),
    coordinator: User = Depends(require_coordinator),
) -> MatchRunResponse:
    result = run_matcher(db, dry_run=body.dry_run)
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
