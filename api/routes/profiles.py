from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from db import get_db
from deps import get_current_user
from models import Profile, User
from schemas import ProfileResponse, ProfileUpsertRequest

router = APIRouter(prefix="/profiles", tags=["profiles"])


def _to_response(user: User, profile: Profile) -> ProfileResponse:
    return ProfileResponse(
        user_id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        interests=profile.interests,
        goals=profile.goals,
        availability=profile.availability,
        major=profile.major,
        year=profile.year,
        bio=profile.bio,
    )


@router.post("", response_model=ProfileResponse)
def upsert_profile(
    body: ProfileUpsertRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ProfileResponse:
    profile = db.query(Profile).filter(Profile.user_id == user.id).first()
    if profile is None:
        profile = Profile(user_id=user.id)
        db.add(profile)

    profile.interests = body.interests
    profile.goals = body.goals
    profile.availability = body.availability
    profile.major = body.major
    profile.year = body.year
    profile.bio = body.bio

    db.commit()
    db.refresh(profile)

    return _to_response(user, profile)


@router.get("/me", response_model=ProfileResponse)
def get_my_profile(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ProfileResponse:
    profile = db.query(Profile).filter(Profile.user_id == user.id).first()
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not created yet")

    return _to_response(user, profile)
