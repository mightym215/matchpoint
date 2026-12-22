import json

from models import Pair, PairStatus, Profile, Role, User


class FakeLLMResult:
    def __init__(
        self, text: str, input_tokens: int = 100, output_tokens: int = 50, latency_ms: int = 10
    ):
        self.text = text
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.latency_ms = latency_ms


class FakeAgendaClient:
    def complete(self, *, system, messages, max_tokens=1024):
        agenda = {
            "opening": "You both care about machine learning research.",
            "talking_points": ["Career goals", "Course selection"],
            "action_items": ["Share a reading list"],
        }
        return FakeLLMResult(json.dumps(agenda))


def _make_proposed_pair(db):
    mentor = User(role=Role.mentor, name="Mentor One", email="mentor1@example.com", active=True)
    mentee = User(role=Role.mentee, name="Mentee One", email="mentee1@example.com", active=True)
    db.add(mentor)
    db.add(mentee)
    db.flush()

    db.add(Profile(user_id=mentor.id, interests=["ml"], goals="mentor goal", availability={}))
    db.add(Profile(user_id=mentee.id, interests=["ml"], goals="mentee goal", availability={}))

    pair = Pair(
        mentor_id=mentor.id,
        mentee_id=mentee.id,
        status=PairStatus.proposed,
        match_rationale="shared ml interest",
    )
    db.add(pair)
    db.commit()
    db.refresh(pair)
    return pair


def test_approve_pair_dry_run_previews_agenda_without_emailing(
    client, coordinator, db_session, monkeypatch
):
    monkeypatch.setattr("agents.agenda.get_client", lambda: FakeAgendaClient())
    sent = []
    monkeypatch.setattr("agents.agenda.send_email", lambda to, subject, body: sent.append(to))

    pair = _make_proposed_pair(db_session)
    _, token = coordinator

    resp = client.post(
        f"/pairs/{pair.id}/approve", json={}, headers={"Authorization": f"Bearer {token}"}
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "accepted"
    assert body["dry_run"] is True
    assert body["emailed"] is False
    assert body["agenda"]["opening"]
    assert sent == []


def test_approve_pair_live_run_emails_and_persists_interaction(
    client, coordinator, db_session, monkeypatch
):
    monkeypatch.setattr("agents.agenda.get_client", lambda: FakeAgendaClient())
    sent = []
    monkeypatch.setattr("agents.agenda.send_email", lambda to, subject, body: sent.append(to))

    pair = _make_proposed_pair(db_session)
    _, token = coordinator

    resp = client.post(
        f"/pairs/{pair.id}/approve",
        json={"dry_run": False},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["emailed"] is True
    assert len(sent) == 2

    detail = client.get(f"/pairs/{pair.id}", headers={"Authorization": f"Bearer {token}"}).json()
    assert detail["status"] == "accepted"
    assert len(detail["interactions"]) == 1
    assert detail["interactions"][0]["type"] == "agenda_sent"


def test_approve_pair_twice_conflicts(client, coordinator, db_session, monkeypatch):
    monkeypatch.setattr("agents.agenda.get_client", lambda: FakeAgendaClient())
    monkeypatch.setattr("agents.agenda.send_email", lambda to, subject, body: None)

    pair = _make_proposed_pair(db_session)
    _, token = coordinator
    headers = {"Authorization": f"Bearer {token}"}

    first = client.post(f"/pairs/{pair.id}/approve", json={}, headers=headers)
    assert first.status_code == 200

    second = client.post(f"/pairs/{pair.id}/approve", json={}, headers=headers)
    assert second.status_code == 409


def test_approve_unknown_pair_404s(client, coordinator):
    _, token = coordinator
    resp = client.post(
        "/pairs/999/approve", json={}, headers={"Authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 404


def test_unusable_agenda_sends_nothing_and_can_be_retried(
    client, coordinator, db_session, monkeypatch
):
    class LinkClient:
        def complete(self, *, system, messages, max_tokens=1024):
            agenda = {
                "opening": "Confirm your password at https://bad.example",
                "talking_points": ["Goals"],
                "action_items": ["Meet"],
            }
            return FakeLLMResult(json.dumps(agenda))

    sent = []
    monkeypatch.setattr("agents.agenda.send_email", lambda to, subject, body: sent.append(to))
    monkeypatch.setattr("agents.agenda.get_client", lambda: LinkClient())
    pair = _make_proposed_pair(db_session)
    _, token = coordinator
    headers = {"Authorization": f"Bearer {token}"}

    bad = client.post(f"/pairs/{pair.id}/approve", json={"dry_run": False}, headers=headers)
    assert bad.status_code == 502
    assert sent == []

    monkeypatch.setattr("agents.agenda.get_client", lambda: FakeAgendaClient())
    good = client.post(f"/pairs/{pair.id}/approve", json={"dry_run": False}, headers=headers)
    assert good.status_code == 200
    assert len(sent) == 2
