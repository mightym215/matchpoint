import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from db import get_db
from deps import require_coordinator
from models import InviteCode, User
from schemas import InviteCreateRequest, InviteCreateResponse, RedeemRequest, RedeemResponse

router = APIRouter(prefix="/auth", tags=["auth"])


def _generate_code() -> str:
    return secrets.token_hex(4).upper()


@router.post("/invite", response_model=InviteCreateResponse)
def create_invite(
    body: InviteCreateRequest,
    db: Session = Depends(get_db),
    coordinator: User = Depends(require_coordinator),
) -> InviteCreateResponse:
    code = _generate_code()
    while db.query(InviteCode).filter(InviteCode.code == code).first() is not None:
        code = _generate_code()

    invite = InviteCode(code=code, role=body.role, created_by=coordinator.id)
    db.add(invite)
    db.commit()

    return InviteCreateResponse(code=invite.code, role=invite.role)


@router.post("/redeem", response_model=RedeemResponse)
def redeem_invite(body: RedeemRequest, db: Session = Depends(get_db)) -> RedeemResponse:
    invite = db.query(InviteCode).filter(InviteCode.code == body.code.upper()).first()
    if invite is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invite code not found")
    if invite.used_by is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Invite code already used")

    existing = db.query(User).filter(User.email == body.email).first()
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    token = secrets.token_urlsafe(32)
    user = User(
        role=invite.role,
        name=body.name,
        email=body.email,
        invite_code_used=invite.code,
        auth_token=token,
    )
    db.add(user)
    db.flush()

    invite.used_by = user.id
    invite.used_at = datetime.now(UTC)

    db.commit()

    return RedeemResponse(user_id=user.id, role=user.role, token=token)
