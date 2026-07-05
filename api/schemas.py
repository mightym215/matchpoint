from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from models import Role


class InviteCreateRequest(BaseModel):
    role: Role


class InviteCreateResponse(BaseModel):
    code: str
    role: Role


class RedeemRequest(BaseModel):
    code: str
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr


class RedeemResponse(BaseModel):
    user_id: int
    role: Role
    token: str


class ProfileUpsertRequest(BaseModel):
    interests: list[str] = Field(default_factory=list)
    goals: str = ""
    availability: dict = Field(default_factory=dict)
    major: str | None = None
    year: str | None = None
    bio: str = ""


class ProfileResponse(BaseModel):
    user_id: int
    name: str
    email: str
    role: Role
    interests: list[str]
    goals: str
    availability: dict
    major: str | None
    year: str | None
    bio: str

    model_config = {"from_attributes": True}


class UserResponse(BaseModel):
    id: int
    role: Role
    name: str
    email: str
    active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class MatchRunRequest(BaseModel):
    dry_run: bool = True


class ProposedPairResponse(BaseModel):
    pair_id: int | None
    mentor_id: int
    mentee_id: int
    score: int
    rationale: str


class MatchRunResponse(BaseModel):
    dry_run: bool
    proposed_pairs: list[ProposedPairResponse]
