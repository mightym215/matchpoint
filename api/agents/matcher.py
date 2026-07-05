"""Matcher agent: proposes mentor/mentee pairs.

Pipeline: pull unmatched users -> deterministic availability-overlap
prefilter (keeps token cost sane) -> LLM scores the surviving candidates
-> greedy assignment picks the best non-conflicting pairing per run.

`score_candidates` is the reusable "scoring function" the eval harness
(evals/match_eval.py) calls directly against hand-labeled pairs.
"""

import json
import re
from dataclasses import dataclass

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from llm.client import LLMClient, get_client
from models import AgentName, AgentRun, Pair, PairStatus, Profile, Role, User

_SYSTEM_PROMPT = """You are a mentorship-matching scoring engine for a university \
engineering scholars program. For each mentor/mentee pair given, score how well they \
would work together on a scale of 1-10, based only on shared or complementary \
interests, how well the mentee's stated goals align with the mentor's background, \
and their availability overlap. Ground every rationale in specifics from the given \
profiles; never invent facts not present in them.

Respond with ONLY a JSON array, one object per pair, in the same order as given, \
each with exactly these keys: mentor_id (int), mentee_id (int), score (int 1-10), \
rationale (string, 1-2 sentences). No prose before or after the JSON."""

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


class ProfileSnapshot(BaseModel):
    user_id: int
    name: str
    role: Role
    interests: list[str]
    goals: str
    availability: dict
    major: str | None
    year: str | None
    bio: str


class CandidatePair(BaseModel):
    mentor: ProfileSnapshot
    mentee: ProfileSnapshot


class MatchScore(BaseModel):
    mentor_id: int
    mentee_id: int
    score: int = Field(ge=1, le=10)
    rationale: str


@dataclass
class LLMUsage:
    input_tokens: int
    output_tokens: int
    latency_ms: int

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass
class ProposedMatch:
    mentor_id: int
    mentee_id: int
    score: int
    rationale: str
    pair_id: int | None = None


@dataclass
class MatcherRunResult:
    dry_run: bool
    proposals: list[ProposedMatch]


def get_users_with_profiles(db: Session, role: Role) -> list[User]:
    return (
        db.query(User)
        .join(Profile, Profile.user_id == User.id)
        .filter(User.role == role, User.active.is_(True))
        .all()
    )


def get_unmatched_users(db: Session, role: Role) -> list[User]:
    not_ended = Pair.status != PairStatus.ended
    busy_mentor_ids = {row[0] for row in db.query(Pair.mentor_id).filter(not_ended)}
    busy_mentee_ids = {row[0] for row in db.query(Pair.mentee_id).filter(not_ended)}
    busy_ids = busy_mentor_ids | busy_mentee_ids

    users = get_users_with_profiles(db, role)
    if not busy_ids:
        return users
    return [u for u in users if u.id not in busy_ids]


def get_profile(db: Session, user_id: int) -> ProfileSnapshot:
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise ValueError(f"User {user_id} not found")
    profile = db.query(Profile).filter(Profile.user_id == user_id).first()
    if profile is None:
        raise ValueError(f"Profile for user {user_id} not found")

    return ProfileSnapshot(
        user_id=user.id,
        name=user.name,
        role=user.role,
        interests=profile.interests,
        goals=profile.goals,
        availability=profile.availability,
        major=profile.major,
        year=profile.year,
        bio=profile.bio,
    )


def propose_pair(db: Session, mentor_id: int, mentee_id: int, rationale: str) -> Pair:
    pair = Pair(
        mentor_id=mentor_id,
        mentee_id=mentee_id,
        status=PairStatus.proposed,
        match_rationale=rationale,
    )
    db.add(pair)
    db.flush()
    return pair


def _availability_overlap(a: dict, b: dict) -> int:
    overlap = 0
    for day, slots in a.items():
        overlap += len(set(slots) & set(b.get(day, [])))
    return overlap


def build_candidate_pairs(
    mentors: list[ProfileSnapshot], mentees: list[ProfileSnapshot]
) -> list[CandidatePair]:
    """Deterministic prefilter: keep mentor/mentee combos with availability
    overlap. If a mentee has no overlapping mentor at all, fall back to
    considering every mentor for them rather than excluding them silently."""
    pairs: list[CandidatePair] = []
    for mentee in mentees:
        surviving = [
            m for m in mentors if _availability_overlap(m.availability, mentee.availability) > 0
        ]
        if not surviving:
            surviving = mentors
        pairs.extend(CandidatePair(mentor=mentor, mentee=mentee) for mentor in surviving)
    return pairs


def _build_prompt(candidates: list[CandidatePair]) -> str:
    payload = [
        {
            "mentor_id": c.mentor.user_id,
            "mentee_id": c.mentee.user_id,
            "mentor": {
                "interests": c.mentor.interests,
                "goals": c.mentor.goals,
                "major": c.mentor.major,
                "year": c.mentor.year,
                "bio": c.mentor.bio,
                "availability": c.mentor.availability,
            },
            "mentee": {
                "interests": c.mentee.interests,
                "goals": c.mentee.goals,
                "major": c.mentee.major,
                "year": c.mentee.year,
                "bio": c.mentee.bio,
                "availability": c.mentee.availability,
            },
        }
        for c in candidates
    ]
    return json.dumps(payload, indent=2)


def _parse_scores(text: str, expected: set[tuple[int, int]]) -> list[MatchScore]:
    cleaned = _FENCE_RE.sub("", text.strip()).strip()
    try:
        raw = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise ValueError(f"Matcher LLM did not return valid JSON: {text[:500]!r}") from e

    scores = [MatchScore(**item) for item in raw]
    got = {(s.mentor_id, s.mentee_id) for s in scores}
    if got != expected:
        missing, extra = expected - got, got - expected
        raise ValueError(f"Matcher LLM scores incomplete. Missing: {missing}, extra: {extra}")
    return scores


def score_candidates(
    candidates: list[CandidatePair],
    client: LLMClient | None = None,
    batch_size: int = 20,
) -> tuple[list[MatchScore], LLMUsage | None]:
    if not candidates:
        return [], None

    client = client or get_client()
    all_scores: list[MatchScore] = []
    input_tokens = output_tokens = latency_ms = 0

    for start in range(0, len(candidates), batch_size):
        batch = candidates[start : start + batch_size]
        prompt = _build_prompt(batch)
        result = client.complete(
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=200 + 150 * len(batch),
        )
        expected = {(c.mentor.user_id, c.mentee.user_id) for c in batch}
        all_scores.extend(_parse_scores(result.text, expected))
        input_tokens += result.input_tokens
        output_tokens += result.output_tokens
        latency_ms += result.latency_ms

    usage = LLMUsage(input_tokens=input_tokens, output_tokens=output_tokens, latency_ms=latency_ms)
    return all_scores, usage


def _greedy_assign(scores: list[MatchScore]) -> list[ProposedMatch]:
    ranked = sorted(scores, key=lambda s: s.score, reverse=True)
    assigned_mentors: set[int] = set()
    assigned_mentees: set[int] = set()
    proposals: list[ProposedMatch] = []

    for s in ranked:
        if s.mentor_id in assigned_mentors or s.mentee_id in assigned_mentees:
            continue
        assigned_mentors.add(s.mentor_id)
        assigned_mentees.add(s.mentee_id)
        proposals.append(
            ProposedMatch(
                mentor_id=s.mentor_id, mentee_id=s.mentee_id, score=s.score, rationale=s.rationale
            )
        )
    return proposals


def _log_agent_run(
    db: Session,
    *,
    mentor_count: int,
    mentee_count: int,
    candidate_count: int,
    proposals: list[ProposedMatch],
    usage: LLMUsage | None,
) -> None:
    db.add(
        AgentRun(
            agent=AgentName.matcher,
            input={
                "unmatched_mentors": mentor_count,
                "unmatched_mentees": mentee_count,
                "candidates": candidate_count,
            },
            output={
                "proposals": [
                    {
                        "mentor_id": p.mentor_id,
                        "mentee_id": p.mentee_id,
                        "score": p.score,
                        "rationale": p.rationale,
                    }
                    for p in proposals
                ]
            },
            tokens=usage.total_tokens if usage else None,
            latency_ms=usage.latency_ms if usage else None,
        )
    )


def run_matcher(
    db: Session, *, dry_run: bool = True, client: LLMClient | None = None
) -> MatcherRunResult:
    mentors = [get_profile(db, u.id) for u in get_unmatched_users(db, Role.mentor)]
    mentees = [get_profile(db, u.id) for u in get_unmatched_users(db, Role.mentee)]

    if not mentors or not mentees:
        _log_agent_run(
            db,
            mentor_count=len(mentors),
            mentee_count=len(mentees),
            candidate_count=0,
            proposals=[],
            usage=None,
        )
        db.commit()
        return MatcherRunResult(dry_run=dry_run, proposals=[])

    candidates = build_candidate_pairs(mentors, mentees)
    scores, usage = score_candidates(candidates, client=client)
    proposals = _greedy_assign(scores)

    _log_agent_run(
        db,
        mentor_count=len(mentors),
        mentee_count=len(mentees),
        candidate_count=len(candidates),
        proposals=proposals,
        usage=usage,
    )

    if not dry_run:
        for proposal in proposals:
            pair = propose_pair(db, proposal.mentor_id, proposal.mentee_id, proposal.rationale)
            proposal.pair_id = pair.id

    db.commit()
    return MatcherRunResult(dry_run=dry_run, proposals=proposals)
