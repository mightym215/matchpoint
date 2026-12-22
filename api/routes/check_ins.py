import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from agents.nudge import dismiss_check_in, send_check_in
from db import get_db
from deps import require_coordinator
from models import CheckIn, User
from schemas import CheckInDecisionResponse

logger = logging.getLogger("matchpoint.check_ins")

# Coordinators only. The nightly job's secret works for drafting, never for sending.
router = APIRouter(prefix="/check-ins", tags=["check-ins"])


def _answer(check_in: CheckIn) -> CheckInDecisionResponse:
    return CheckInDecisionResponse(id=check_in.id, status=check_in.status)


@router.post("/{check_in_id}/send", response_model=CheckInDecisionResponse)
def send(
    check_in_id: int,
    db: Session = Depends(get_db),
    coordinator: User = Depends(require_coordinator),
) -> CheckInDecisionResponse:
    try:
        return _answer(send_check_in(db, check_in_id, coordinator.id))
    except LookupError as err:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(err)) from err
    except ValueError as err:
        raise HTTPException(status.HTTP_409_CONFLICT, str(err)) from err
    except OSError as err:  # every mail failure (SMTP, HTTP, timeout) is one of these
        logger.exception("Email failed for check-in %s", check_in_id)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "The email service failed, so one or both people may not have gotten this. "
            "It won't be sent again automatically.",
        ) from err


@router.post("/{check_in_id}/dismiss", response_model=CheckInDecisionResponse)
def dismiss(
    check_in_id: int,
    db: Session = Depends(get_db),
    coordinator: User = Depends(require_coordinator),
) -> CheckInDecisionResponse:
    try:
        return _answer(dismiss_check_in(db, check_in_id, coordinator.id))
    except LookupError as err:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(err)) from err
    except ValueError as err:
        raise HTTPException(status.HTTP_409_CONFLICT, str(err)) from err
