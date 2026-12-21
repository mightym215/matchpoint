from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from models import AgentName, CheckInStatus, InteractionType, PairStatus, Role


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


class AgendaResponse(BaseModel):
    opening: str
    talking_points: list[str]
    action_items: list[str]


class PairApproveRequest(BaseModel):
    dry_run: bool = True


class PairApproveResponse(BaseModel):
    pair_id: int
    status: PairStatus
    dry_run: bool
    emailed: bool
    agenda: AgendaResponse


class InteractionResponse(BaseModel):
    type: InteractionType
    payload: dict
    created_at: datetime

    model_config = {"from_attributes": True}


class PairDetailResponse(BaseModel):
    pair_id: int
    mentor_id: int
    mentor_name: str
    mentee_id: int
    mentee_name: str
    status: PairStatus
    match_rationale: str
    created_at: datetime
    interactions: list[InteractionResponse]


class PairSummary(BaseModel):
    pair_id: int
    mentor_id: int
    mentor_name: str
    mentee_id: int
    mentee_name: str
    status: PairStatus
    match_rationale: str
    created_at: datetime


class UnmatchedUserSummary(BaseModel):
    user_id: int
    name: str
    role: Role


class AgentRunSummary(BaseModel):
    id: int
    agent: AgentName
    input: dict
    output: dict
    tokens: int | None
    latency_ms: int | None
    created_at: datetime


class CheckInSummary(BaseModel):
    id: int
    pair_id: int
    mentor_name: str
    mentee_name: str
    subject: str
    body: str
    created_at: datetime


class CheckInDecisionResponse(BaseModel):
    id: int
    status: CheckInStatus


class DashboardSummaryResponse(BaseModel):
    counts: dict[str, int]
    unmatched_users: list[UnmatchedUserSummary]
    proposed_pairs: list[PairSummary]
    waiting_check_ins: list[CheckInSummary]
    stale_pairs: list[PairSummary]
    recent_agent_runs: list[AgentRunSummary]


class NudgeRunRequest(BaseModel):
    dry_run: bool = True
    days: int = 30


class NudgeResultResponse(BaseModel):
    pair_id: int
    subject: str
    body: str
    queued: bool


class NudgeRunResponse(BaseModel):
    dry_run: bool
    nudges: list[NudgeResultResponse]


class PrecisionAtK(BaseModel):
    k: int
    precision: float | None


class ScoreDistributionBucket(BaseModel):
    score: int
    good: int
    bad: int


class EvalSummaryResponse(BaseModel):
    generated_at: datetime
    good_threshold: int
    total: int
    accuracy: float
    precision_at_k: list[PrecisionAtK]
    distribution: list[ScoreDistributionBucket]
