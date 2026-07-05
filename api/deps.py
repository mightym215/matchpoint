import os

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from db import get_db
from models import Role, User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    user = db.query(User).filter(User.auth_token == credentials.credentials).first()
    if user is None or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    return user


def require_coordinator(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.coordinator:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Coordinator role required")
    return user


def require_cron_or_coordinator(
    x_cron_secret: str | None = Header(default=None),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> None:
    """Accepts either the scheduled cron workflow's shared secret (no user
    session available) or a coordinator's bearer token (manual trigger)."""
    cron_secret = os.getenv("CRON_SECRET")
    if cron_secret and x_cron_secret == cron_secret:
        return

    if credentials is not None:
        user = db.query(User).filter(User.auth_token == credentials.credentials).first()
        if user is not None and user.active and user.role == Role.coordinator:
            return

    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or invalid cron credentials")
