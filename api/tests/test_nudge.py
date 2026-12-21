import json
from datetime import timedelta

import pytest

from agents.nudge import get_stale_pairs, run_nudge_agent
from models import (
    AgentRun,
    Interaction,
    InteractionType,
    Pair,
    PairStatus,
    Profile,
    Role,
    User,
    utcnow,
)


class FakeLLMResult:
    def __init__(
        self, text: str, input_tokens: int = 80, output_tokens: int = 40, latency_ms: int = 5
    ):
        self.text = text
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.latency_ms = latency_ms


class FakeNudgeClient:
    def complete(self, *, system, messages, max_tokens=1024):
        draft = {
            "subject": "Checking in!",
            "body": "It's been a while — want to find time to meet?",
        }
        return FakeLLMResult(json.dumps(draft))


_pair_counter = 0


def _make_pair(db, *, status=PairStatus.accepted, created_at=None):
    global _pair_counter
    _pair_counter += 1
    n = _pair_counter
    mentor = User(role=Role.mentor, name="Mentor One", email=f"mentor{n}@example.com", active=True)
    mentee = User(role=Role.mentee, name="Mentee One", email=f"mentee{n}@example.com", active=True)
    db.add(mentor)
    db.add(mentee)
    db.flush()

    db.add(Profile(user_id=mentor.id, interests=["ml"], goals="mentor goal", availability={}))
    db.add(Profile(user_id=mentee.id, interests=["ml"], goals="mentee goal", availability={}))

    pair = Pair(
        mentor_id=mentor.id,
        mentee_id=mentee.id,
        status=status,
        match_rationale="shared ml interest",
        **({"created_at": created_at} if created_at is not None else {}),
    )
    db.add(pair)
    db.commit()
    db.refresh(pair)
    return pair


def test_get_stale_pairs_flags_inactive_pairs_with_no_interactions(db_session):
    old_pair = _make_pair(db_session, created_at=utcnow() - timedelta(days=40))
    recent_pair = _make_pair(db_session, created_at=utcnow())

    stale = get_stale_pairs(db_session, days=30)

    assert [p.id for p in stale] == [old_pair.id]
    assert recent_pair.id not in [p.id for p in stale]


def test_get_stale_pairs_uses_latest_interaction_not_creation_time(db_session):
    pair = _make_pair(db_session, created_at=utcnow() - timedelta(days=40))
    db_session.add(
        Interaction(
            pair_id=pair.id,
            type=InteractionType.checkin_logged,
            payload={},
            created_at=utcnow() - timedelta(days=2),
        )
    )
    db_session.commit()

    stale = get_stale_pairs(db_session, days=30)

    assert pair.id not in [p.id for p in stale]


def test_get_stale_pairs_ignores_proposed_and_ended_pairs(db_session):
    proposed = _make_pair(
        db_session, status=PairStatus.proposed, created_at=utcnow() - timedelta(days=40)
    )
    ended = _make_pair(
        db_session, status=PairStatus.ended, created_at=utcnow() - timedelta(days=40)
    )

    stale_ids = {p.id for p in get_stale_pairs(db_session, days=30)}

    assert proposed.id not in stale_ids
    assert ended.id not in stale_ids


def test_run_nudge_agent_dry_run_does_not_email_or_mark_stale(db_session, monkeypatch):
    pair = _make_pair(db_session, created_at=utcnow() - timedelta(days=40))
    monkeypatch.setattr("agents.nudge.get_client", lambda: FakeNudgeClient())
    sent = []
    monkeypatch.setattr("agents.nudge.send_email", lambda to, subject, body: sent.append(to))

    result = run_nudge_agent(db_session, dry_run=True)

    assert len(result.nudges) == 1
    assert result.nudges[0].emailed is False
    assert sent == []
    db_session.refresh(pair)
    assert pair.status == PairStatus.accepted
    assert db_session.query(Interaction).count() == 0
    assert db_session.query(AgentRun).filter(AgentRun.agent == "nudge").count() == 1


def test_run_nudge_agent_live_run_emails_marks_stale_and_logs_interaction(db_session, monkeypatch):
    pair = _make_pair(db_session, created_at=utcnow() - timedelta(days=40))
    monkeypatch.setattr("agents.nudge.get_client", lambda: FakeNudgeClient())
    sent = []
    monkeypatch.setattr("agents.nudge.send_email", lambda to, subject, body: sent.append(to))

    result = run_nudge_agent(db_session, dry_run=False)

    mentor_email = db_session.query(User).filter(User.id == pair.mentor_id).one().email
    mentee_email = db_session.query(User).filter(User.id == pair.mentee_id).one().email

    assert result.nudges[0].emailed is True
    assert sorted(sent) == sorted([mentor_email, mentee_email])
    db_session.refresh(pair)
    assert pair.status == PairStatus.stale

    interaction = db_session.query(Interaction).one()
    assert interaction.pair_id == pair.id
    assert interaction.type == InteractionType.nudge_sent


def test_run_nudge_agent_with_no_stale_pairs_is_a_noop(db_session, monkeypatch):
    _make_pair(db_session, created_at=utcnow())
    monkeypatch.setattr("agents.nudge.get_client", lambda: FakeNudgeClient())

    result = run_nudge_agent(db_session, dry_run=True)

    assert result.nudges == []
    assert db_session.query(AgentRun).count() == 0


def test_nudge_run_endpoint_requires_cron_secret_or_coordinator(client, coordinator, monkeypatch):
    monkeypatch.setattr("agents.nudge.get_client", lambda: FakeNudgeClient())
    monkeypatch.setattr("agents.nudge.send_email", lambda to, subject, body: None)
    monkeypatch.setenv("CRON_SECRET", "shh")

    unauthorized = client.post("/agents/nudge/run", json={})
    assert unauthorized.status_code == 401

    with_secret = client.post("/agents/nudge/run", json={}, headers={"X-Cron-Secret": "shh"})
    assert with_secret.status_code == 200

    _, token = coordinator
    with_coordinator = client.post(
        "/agents/nudge/run", json={}, headers={"Authorization": f"Bearer {token}"}
    )
    assert with_coordinator.status_code == 200

    wrong_secret = client.post("/agents/nudge/run", json={}, headers={"X-Cron-Secret": "nope"})
    assert wrong_secret.status_code == 401


class ScriptedClient:
    """Answers each call with the next text, like a model having a bad day."""

    def __init__(self, *texts):
        self.texts = list(texts)

    def complete(self, *, system, messages, max_tokens=1024):
        return FakeLLMResult(self.texts.pop(0))


GOOD = json.dumps({"subject": "Time to catch up?", "body": "Want to find a time this week?"})


def test_one_bad_draft_does_not_repeat_or_block_other_check_ins(db_session, monkeypatch):
    for _ in range(3):
        _make_pair(db_session, created_at=utcnow() - timedelta(days=40))
    sent = []
    monkeypatch.setattr("agents.nudge.send_email", lambda to, subject, body: sent.append(to))

    first = ScriptedClient(GOOD, '{"subject": "Hel', GOOD)
    run_nudge_agent(db_session, dry_run=False, client=first)
    assert len(sent) == 4, "the pairs before and after the bad draft both hear from us"

    run_nudge_agent(db_session, dry_run=False, client=ScriptedClient(GOOD))
    assert len(sent) == 6, "the next night only retries the pair that was skipped"
    assert len(set(sent)) == 6, "nobody is emailed twice"


@pytest.mark.parametrize(
    "body",
    [
        "",
        "   ",
        "Log in at https://bad.example",
        "Write to me@bad.example",
        "<img src=x>",
        "a" * 2000,
    ],
)
def test_unsafe_drafts_are_never_sent(db_session, monkeypatch, body):
    _make_pair(db_session, created_at=utcnow() - timedelta(days=40))
    sent = []
    monkeypatch.setattr("agents.nudge.send_email", lambda *args: sent.append(args))

    client = ScriptedClient(json.dumps({"subject": "Hi", "body": body}))
    result = run_nudge_agent(db_session, dry_run=False, client=client)

    assert result.nudges == []
    assert sent == []
