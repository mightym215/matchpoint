"""compute_metrics is a pure function (no DB/LLM), so it's tested directly
here rather than through the full match_eval.py pipeline."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from agents.matcher import MatchScore  # noqa: E402
from match_eval import compute_metrics  # noqa: E402
from models import EvalLabelValue  # noqa: E402


def _score(mentor_id: int, mentee_id: int, score: int) -> MatchScore:
    return MatchScore(mentor_id=mentor_id, mentee_id=mentee_id, score=score, rationale="x")


def test_precision_at_k_is_na_when_fewer_labels_than_k():
    """Regression test: precision@k used to silently compute over every
    label when there were fewer than k of them, misrepresenting e.g.
    "precision@20" as a measurement over only 3 pairs."""
    scores = [_score(1, 1, 8), _score(2, 2, 3), _score(3, 3, 9)]
    label_map = {
        (1, 1): EvalLabelValue.good,
        (2, 2): EvalLabelValue.bad,
        (3, 3): EvalLabelValue.good,
    }

    metrics = compute_metrics(scores, label_map)

    assert metrics["precision_at_k"][5] is None
    assert metrics["precision_at_k"][10] is None
    assert metrics["precision_at_k"][20] is None


def test_precision_at_k_computes_when_enough_labels():
    scores = [_score(i, i, 10 if i < 5 else 1) for i in range(5)]
    label_map = {(i, i): (EvalLabelValue.good if i < 5 else EvalLabelValue.bad) for i in range(5)}

    metrics = compute_metrics(scores, label_map)

    assert metrics["precision_at_k"][5] == 1.0
    assert metrics["precision_at_k"][10] is None


def test_accuracy_matches_threshold_agreement():
    scores = [_score(1, 1, 8), _score(2, 2, 2)]
    label_map = {(1, 1): EvalLabelValue.good, (2, 2): EvalLabelValue.bad}

    metrics = compute_metrics(scores, label_map)

    assert metrics["accuracy"] == 1.0
    assert metrics["total"] == 2
