from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from agents.orchestrator import dispatch_agenda
from db import get_db
from deps import require_coordinator
from models import Interaction, Pair, PairStatus, User
from schemas import (
    AgendaResponse,
    InteractionResponse,
    PairApproveRequest,
    PairApproveResponse,
    PairDetailResponse,
)

router = APIRouter(prefix="/pairs", tags=["pairs"])


@router.post("/{pair_id}/approve", response_model=PairApproveResponse)
def approve_pair(
    pair_id: int,
    body: PairApproveRequest,
    db: Session = Depends(get_db),
    coordinator: User = Depends(require_coordinator),
) -> PairApproveResponse:
    pair = db.query(Pair).filter(Pair.id == pair_id).first()
    if pair is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pair not found")
    if pair.status != PairStatus.proposed:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Pair is not proposed (currently {pair.status.value})"
        )

    pair.status = PairStatus.accepted
    db.flush()

    try:
        result = dispatch_agenda(db, pair_id=pair_id, dry_run=body.dry_run)
    except ValueError as err:
        db.rollback()
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "The agenda draft wasn't usable, so nothing was sent. Try approving again.",
        ) from err

    return PairApproveResponse(
        pair_id=pair_id,
        status=pair.status,
        dry_run=result.dry_run,
        emailed=result.emailed,
        agenda=AgendaResponse(
            opening=result.agenda.opening,
            talking_points=result.agenda.talking_points,
            action_items=result.agenda.action_items,
        ),
    )


@router.get("/{pair_id}", response_model=PairDetailResponse)
def get_pair(
    pair_id: int,
    db: Session = Depends(get_db),
    coordinator: User = Depends(require_coordinator),
) -> PairDetailResponse:
    pair = db.query(Pair).filter(Pair.id == pair_id).first()
    if pair is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pair not found")

    mentor = db.query(User).filter(User.id == pair.mentor_id).first()
    mentee = db.query(User).filter(User.id == pair.mentee_id).first()
    interactions = (
        db.query(Interaction)
        .filter(Interaction.pair_id == pair_id)
        .order_by(Interaction.created_at)
        .all()
    )

    return PairDetailResponse(
        pair_id=pair.id,
        mentor_id=pair.mentor_id,
        mentor_name=mentor.name if mentor else "Unknown",
        mentee_id=pair.mentee_id,
        mentee_name=mentee.name if mentee else "Unknown",
        status=pair.status,
        match_rationale=pair.match_rationale,
        created_at=pair.created_at,
        interactions=[InteractionResponse.model_validate(i) for i in interactions],
    )
