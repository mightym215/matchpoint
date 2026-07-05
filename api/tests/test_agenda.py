import json

from agents.agenda import run_agenda_agent
from models import AgentRun, Interaction, InteractionType, Pair, PairStatus, Profile, Role, User


class FakeLLMResult:
    def __init__(
        self, text: str, input_tokens: int = 100, output_tokens: int = 50, latency_ms: int = 10
    ):
        self.text = text
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.latency_ms = latency_ms


class FakeAgendaClient:
    def __init__(self):
        self.calls = 0

    def complete(self, *, system, messages, max_tokens=1024):
        self.calls += 1
        agenda = {
            "opening": "You both care about machine learning research.",
            "talking_points": ["Career goals", "Course selection", "Research opportunities"],
            "action_items": ["Share a reading list", "Schedule a biweekly check-in"],
        }
        return FakeLLMResult(json.dumps(agenda))


def _make_pair(db):
    mentor = User(role=Role.mentor, name="Mentor One", email="mentor1@example.com", active=True)
    mentee = User(role=Role.mentee, name="Mentee One", email="mentee1@example.com", active=True)
    db.add(mentor)
    db.add(mentee)
    db.flush()

    db.add(Profile(user_id=mentor.id, interests=["ml"], goals="mentor goal", availability={}))
    db.add(
        Profile(user_id=mentee.id, interests=["ml"], goals="land an ml internship", availability={})
    )

    pair = Pair(
        mentor_id=mentor.id,
        mentee_id=mentee.id,
        status=PairStatus.accepted,
        match_rationale="shared ml interest",
    )
    db.add(pair)
    db.commit()
    db.refresh(pair)
    return pair


def test_run_agenda_agent_dry_run_does_not_email_or_log_interaction(db_session, monkeypatch):
    pair = _make_pair(db_session)
    fake_client = FakeAgendaClient()
    monkeypatch.setattr("agents.agenda.get_client", lambda: fake_client)

    sent = []
    monkeypatch.setattr("agents.agenda.send_email", lambda to, subject, body: sent.append(to))

    result = run_agenda_agent(db_session, pair_id=pair.id, dry_run=True)

    assert result.dry_run is True
    assert result.emailed is False
    assert result.agenda.opening
    assert sent == []
    assert db_session.query(Interaction).count() == 0
    assert db_session.query(AgentRun).filter(AgentRun.agent == "agenda").count() == 1


def test_run_agenda_agent_live_run_emails_and_logs_interaction(db_session, monkeypatch):
    pair = _make_pair(db_session)
    fake_client = FakeAgendaClient()
    monkeypatch.setattr("agents.agenda.get_client", lambda: fake_client)

    sent = []
    monkeypatch.setattr("agents.agenda.send_email", lambda to, subject, body: sent.append(to))

    result = run_agenda_agent(db_session, pair_id=pair.id, dry_run=False)

    assert result.emailed is True
    assert sorted(sent) == sorted(["mentor1@example.com", "mentee1@example.com"])

    interaction = db_session.query(Interaction).one()
    assert interaction.pair_id == pair.id
    assert interaction.type == InteractionType.agenda_sent
    assert interaction.payload["agenda"]["opening"] == result.agenda.opening
