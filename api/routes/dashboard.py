from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from agents.matcher import get_unmatched_users
from db import get_db
from deps import require_coordinator
from models import AgentRun, CheckIn, CheckInStatus, Pair, PairStatus, Role, User
from schemas import (
    AgentRunSummary,
    CheckInSummary,
    DashboardSummaryResponse,
    PairSummary,
    UnmatchedUserSummary,
)

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _pair_summaries(db: Session, status: PairStatus) -> list[PairSummary]:
    pairs = (
        db.query(Pair).filter(Pair.status == status).order_by(Pair.created_at.desc()).all()
    )
    summaries = []
    for pair in pairs:
        mentor = db.query(User).filter(User.id == pair.mentor_id).first()
        mentee = db.query(User).filter(User.id == pair.mentee_id).first()
        summaries.append(
            PairSummary(
                pair_id=pair.id,
                mentor_id=pair.mentor_id,
                mentor_name=mentor.name if mentor else "Unknown",
                mentee_id=pair.mentee_id,
                mentee_name=mentee.name if mentee else "Unknown",
                status=pair.status,
                match_rationale=pair.match_rationale,
                created_at=pair.created_at,
            )
        )
    return summaries


def _waiting_check_ins(db: Session) -> list[CheckInSummary]:
    names = {user.id: user.name for user in db.query(User).all()}
    rows = (
        db.query(CheckIn, Pair)
        .join(Pair, Pair.id == CheckIn.pair_id)
        .filter(CheckIn.status == CheckInStatus.waiting)
        .order_by(CheckIn.created_at)
        .all()
    )
    return [
        CheckInSummary(
            id=check_in.id,
            pair_id=pair.id,
            mentor_name=names.get(pair.mentor_id, "Unknown"),
            mentee_name=names.get(pair.mentee_id, "Unknown"),
            subject=check_in.subject,
            body=check_in.body,
            created_at=check_in.created_at,
        )
        for check_in, pair in rows
    ]


@router.get("/summary", response_model=DashboardSummaryResponse)
def dashboard_summary(
    db: Session = Depends(get_db),
    coordinator: User = Depends(require_coordinator),
) -> DashboardSummaryResponse:
    unmatched_mentors = get_unmatched_users(db, Role.mentor)
    unmatched_mentees = get_unmatched_users(db, Role.mentee)

    counts = {
        "unmatched_mentors": len(unmatched_mentors),
        "unmatched_mentees": len(unmatched_mentees),
        "proposed": db.query(Pair).filter(Pair.status == PairStatus.proposed).count(),
        "accepted": db.query(Pair).filter(Pair.status == PairStatus.accepted).count(),
        "active": db.query(Pair).filter(Pair.status == PairStatus.active).count(),
        "stale": db.query(Pair).filter(Pair.status == PairStatus.stale).count(),
        "ended": db.query(Pair).filter(Pair.status == PairStatus.ended).count(),
    }

    unmatched_users = [
        UnmatchedUserSummary(user_id=u.id, name=u.name, role=u.role)
        for u in [*unmatched_mentors, *unmatched_mentees]
    ]

    recent_agent_runs = (
        db.query(AgentRun).order_by(AgentRun.created_at.desc()).limit(20).all()
    )

    return DashboardSummaryResponse(
        counts=counts,
        unmatched_users=unmatched_users,
        proposed_pairs=_pair_summaries(db, PairStatus.proposed),
        waiting_check_ins=_waiting_check_ins(db),
        stale_pairs=_pair_summaries(db, PairStatus.stale),
        recent_agent_runs=[
            AgentRunSummary(
                id=run.id,
                agent=run.agent,
                input=run.input,
                output=run.output,
                tokens=run.tokens,
                latency_ms=run.latency_ms,
                created_at=run.created_at,
            )
            for run in recent_agent_runs
        ],
    )
