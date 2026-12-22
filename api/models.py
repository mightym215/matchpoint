import enum
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(UTC)


JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class Role(enum.StrEnum):
    mentor = "mentor"
    mentee = "mentee"
    coordinator = "coordinator"


class PairStatus(enum.StrEnum):
    proposed = "proposed"
    accepted = "accepted"
    active = "active"
    stale = "stale"
    ended = "ended"


class InteractionType(enum.StrEnum):
    agenda_sent = "agenda_sent"
    nudge_sent = "nudge_sent"
    checkin_logged = "checkin_logged"


class CheckInStatus(enum.StrEnum):
    waiting = "waiting"
    sent = "sent"
    dismissed = "dismissed"


class AgentName(enum.StrEnum):
    matcher = "matcher"
    agenda = "agenda"
    nudge = "nudge"


class EvalLabelValue(enum.StrEnum):
    good = "good"
    bad = "bad"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role: Mapped[Role] = mapped_column(Enum(Role, name="role"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True, index=True)
    invite_code_used: Mapped[str | None] = mapped_column(String(32), nullable=True)
    auth_token: Mapped[str | None] = mapped_column(
        String(64), nullable=True, unique=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    active: Mapped[bool] = mapped_column(default=True)

    profile: Mapped["Profile | None"] = relationship(back_populates="user", uselist=False)


class InviteCode(Base):
    __tablename__ = "invite_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    role: Mapped[Role] = mapped_column(Enum(Role, name="role"), nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    used_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, unique=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, unique=True)
    interests: Mapped[list[str]] = mapped_column(JSONVariant, default=list)
    goals: Mapped[str] = mapped_column(Text, default="")
    availability: Mapped[dict] = mapped_column(JSONVariant, default=dict)
    major: Mapped[str | None] = mapped_column(String(200), nullable=True)
    year: Mapped[str | None] = mapped_column(String(50), nullable=True)
    bio: Mapped[str] = mapped_column(Text, default="")

    user: Mapped["User"] = relationship(back_populates="profile")


class Pair(Base):
    __tablename__ = "pairs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    mentor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    mentee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    status: Mapped[PairStatus] = mapped_column(
        Enum(PairStatus, name="pair_status"), default=PairStatus.proposed
    )
    match_rationale: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Interaction(Base):
    __tablename__ = "interactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pair_id: Mapped[int] = mapped_column(ForeignKey("pairs.id"), nullable=False)
    type: Mapped[InteractionType] = mapped_column(
        Enum(InteractionType, name="interaction_type"), nullable=False
    )
    payload: Mapped[dict] = mapped_column(JSONVariant, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CheckIn(Base):
    """A check-in the nudge agent drafted. Nothing here is emailed until a
    coordinator sends it."""

    __tablename__ = "check_ins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pair_id: Mapped[int] = mapped_column(ForeignKey("pairs.id"), nullable=False, index=True)
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[CheckInStatus] = mapped_column(
        Enum(CheckInStatus, name="check_in_status"), default=CheckInStatus.waiting
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    agent: Mapped[AgentName] = mapped_column(Enum(AgentName, name="agent_name"), nullable=False)
    input: Mapped[dict] = mapped_column(JSONVariant, default=dict)
    output: Mapped[dict] = mapped_column(JSONVariant, default=dict)
    tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EvalLabel(Base):
    __tablename__ = "eval_labels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    mentor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    mentee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    label: Mapped[EvalLabelValue] = mapped_column(
        Enum(EvalLabelValue, name="eval_label_value"), nullable=False
    )
    labeler: Mapped[str] = mapped_column(String(200), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
