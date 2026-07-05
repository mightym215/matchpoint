import json

from agents.matcher import ProfileSnapshot, build_candidate_pairs, run_matcher
from models import AgentRun, Pair, PairStatus, Profile, Role, User


class FakeLLMResult:
    def __init__(
        self, text: str, input_tokens: int = 100, output_tokens: int = 50, latency_ms: int = 10
    ):
        self.text = text
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.latency_ms = latency_ms


class FakeLLMClient:
    """Stands in for the Anthropic client so tests never hit the network."""

    def __init__(self, score_fn):
        self.score_fn = score_fn
        self.calls = 0

    def complete(self, *, system, messages, max_tokens=1024):
        self.calls += 1
        payload = json.loads(messages[0]["content"])
        scores = [
            {
                "mentor_id": item["mentor_id"],
                "mentee_id": item["mentee_id"],
                "score": self.score_fn(item["mentor_id"], item["mentee_id"]),
                "rationale": "shared interest in machine learning",
            }
            for item in payload
        ]
        return FakeLLMResult(json.dumps(scores))


def _make_user_with_profile(db, role, name, email, interests, availability):
    user = User(role=role, name=name, email=email, active=True)
    db.add(user)
    db.flush()
    profile = Profile(user_id=user.id, interests=interests, goals="goal", availability=availability)
    db.add(profile)
    db.commit()
    db.refresh(user)
    return user


def test_build_candidate_pairs_filters_by_availability_overlap():
    mentor = ProfileSnapshot(
        user_id=1, name="M", role=Role.mentor, interests=[], goals="",
        availability={"monday": ["evening"]}, major=None, year=None, bio="",
    )
    mentee_match = ProfileSnapshot(
        user_id=2, name="A", role=Role.mentee, interests=[], goals="",
        availability={"monday": ["evening"]}, major=None, year=None, bio="",
    )
    mentee_no_overlap = ProfileSnapshot(
        user_id=3, name="B", role=Role.mentee, interests=[], goals="",
        availability={"tuesday": ["morning"]}, major=None, year=None, bio="",
    )

    pairs = build_candidate_pairs([mentor], [mentee_match])
    assert len(pairs) == 1

    # No mentor overlaps mentee_no_overlap's availability at all, so the
    # prefilter falls back to including every mentor rather than excluding
    # the mentee outright.
    fallback_pairs = build_candidate_pairs([mentor], [mentee_no_overlap])
    assert len(fallback_pairs) == 1
    assert fallback_pairs[0].mentor.user_id == 1


def test_run_matcher_dry_run_does_not_persist(db_session, monkeypatch):
    mentor = _make_user_with_profile(
        db_session, Role.mentor, "Mentor One", "mentor1@example.com",
        ["ml"], {"monday": ["evening"]},
    )
    mentee = _make_user_with_profile(
        db_session, Role.mentee, "Mentee One", "mentee1@example.com",
        ["ml"], {"monday": ["evening"]},
    )

    fake_client = FakeLLMClient(lambda m, e: 8)
    monkeypatch.setattr("agents.matcher.get_client", lambda: fake_client)

    result = run_matcher(db_session, dry_run=True)

    assert result.dry_run is True
    assert len(result.proposals) == 1
    assert result.proposals[0].mentor_id == mentor.id
    assert result.proposals[0].mentee_id == mentee.id
    assert result.proposals[0].pair_id is None
    assert db_session.query(Pair).count() == 0
    assert db_session.query(AgentRun).count() == 1


def test_run_matcher_live_run_persists_pairs_and_excludes_them_next_run(db_session, monkeypatch):
    mentor = _make_user_with_profile(
        db_session, Role.mentor, "Mentor One", "mentor1@example.com",
        ["ml"], {"monday": ["evening"]},
    )
    mentee = _make_user_with_profile(
        db_session, Role.mentee, "Mentee One", "mentee1@example.com",
        ["ml"], {"monday": ["evening"]},
    )

    fake_client = FakeLLMClient(lambda m, e: 9)
    monkeypatch.setattr("agents.matcher.get_client", lambda: fake_client)

    result = run_matcher(db_session, dry_run=False)

    assert len(result.proposals) == 1
    pair = db_session.query(Pair).one()
    assert pair.mentor_id == mentor.id
    assert pair.mentee_id == mentee.id
    assert pair.status == PairStatus.proposed

    result2 = run_matcher(db_session, dry_run=True)
    assert result2.proposals == []


def test_run_matcher_greedy_assignment_avoids_double_booking(db_session, monkeypatch):
    _make_user_with_profile(
        db_session, Role.mentor, "Mentor One", "mentor1@example.com",
        ["ml"], {"monday": ["evening"]},
    )
    mentee_a = _make_user_with_profile(
        db_session, Role.mentee, "Mentee A", "menteea@example.com",
        ["ml"], {"monday": ["evening"]},
    )
    _make_user_with_profile(
        db_session, Role.mentee, "Mentee B", "menteeb@example.com",
        ["ml"], {"monday": ["evening"]},
    )

    fake_client = FakeLLMClient(lambda m, e: 9 if e == mentee_a.id else 5)
    monkeypatch.setattr("agents.matcher.get_client", lambda: fake_client)

    result = run_matcher(db_session, dry_run=True)

    assert len(result.proposals) == 1
    assert result.proposals[0].mentee_id == mentee_a.id


def test_run_matcher_with_no_unmatched_users_logs_empty_run(db_session, monkeypatch):
    monkeypatch.setattr("agents.matcher.get_client", lambda: FakeLLMClient(lambda m, e: 5))

    result = run_matcher(db_session, dry_run=True)

    assert result.proposals == []
    assert db_session.query(AgentRun).count() == 1


def _redeem(client, coordinator, role, name, email):
    _, coordinator_token = coordinator
    code = client.post(
        "/auth/invite",
        json={"role": role},
        headers={"Authorization": f"Bearer {coordinator_token}"},
    ).json()["code"]
    redeem = client.post(
        "/auth/redeem", json={"code": code, "name": name, "email": email}
    ).json()
    return redeem["token"]


def test_match_run_endpoint_requires_coordinator(client, coordinator, monkeypatch):
    monkeypatch.setattr("agents.matcher.get_client", lambda: FakeLLMClient(lambda m, e: 7))
    mentor_token = _redeem(client, coordinator, "mentor", "Mentor One", "mentor1@example.com")

    resp = client.post(
        "/agents/match/run", json={}, headers={"Authorization": f"Bearer {mentor_token}"}
    )
    assert resp.status_code == 403


def test_match_run_endpoint_dry_run_default(client, coordinator, monkeypatch):
    monkeypatch.setattr("agents.matcher.get_client", lambda: FakeLLMClient(lambda m, e: 7))
    mentor_token = _redeem(client, coordinator, "mentor", "Mentor One", "mentor1@example.com")
    mentee_token = _redeem(client, coordinator, "mentee", "Mentee One", "mentee1@example.com")

    client.post(
        "/profiles",
        json={"interests": ["ml"], "availability": {"monday": ["evening"]}},
        headers={"Authorization": f"Bearer {mentor_token}"},
    )
    client.post(
        "/profiles",
        json={"interests": ["ml"], "availability": {"monday": ["evening"]}},
        headers={"Authorization": f"Bearer {mentee_token}"},
    )

    _, coordinator_token = coordinator
    resp = client.post(
        "/agents/match/run", json={}, headers={"Authorization": f"Bearer {coordinator_token}"}
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["dry_run"] is True
    assert len(body["proposed_pairs"]) == 1
    assert body["proposed_pairs"][0]["pair_id"] is None
