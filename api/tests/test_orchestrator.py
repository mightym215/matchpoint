"""Routes call the orchestrator, never the specialist agents directly — this
just locks in that the dispatch functions delegate to the right agent with
the right arguments."""

from unittest.mock import MagicMock

from agents import orchestrator


def test_dispatch_match_delegates_to_matcher(monkeypatch):
    fake_result = MagicMock()
    fake_run_matcher = MagicMock(return_value=fake_result)
    monkeypatch.setattr(orchestrator, "run_matcher", fake_run_matcher)

    result = orchestrator.dispatch_match("db", dry_run=False)

    fake_run_matcher.assert_called_once_with("db", dry_run=False, client=None)
    assert result is fake_result


def test_dispatch_agenda_delegates_to_agenda_agent(monkeypatch):
    fake_result = MagicMock()
    fake_run_agenda = MagicMock(return_value=fake_result)
    monkeypatch.setattr(orchestrator, "run_agenda_agent", fake_run_agenda)

    result = orchestrator.dispatch_agenda("db", pair_id=7, dry_run=True)

    fake_run_agenda.assert_called_once_with("db", pair_id=7, dry_run=True, client=None)
    assert result is fake_result


def test_dispatch_nudge_delegates_to_nudge_agent(monkeypatch):
    fake_result = MagicMock()
    fake_run_nudge = MagicMock(return_value=fake_result)
    monkeypatch.setattr(orchestrator, "run_nudge_agent", fake_run_nudge)

    result = orchestrator.dispatch_nudge("db", days=15, dry_run=False)

    fake_run_nudge.assert_called_once_with("db", days=15, dry_run=False, client=None)
    assert result is fake_result
