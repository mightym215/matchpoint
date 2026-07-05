"""Evaluation harness for the matcher agent.

Loads hand-labeled mentor/mentee pairs from eval_labels, runs the matcher's
real scoring function (score_candidates — the same code path production
matching uses) against them, and reports precision@k, accuracy against the
labels, and the score distribution. Writes a markdown report AND a JSON
sibling to evals/reports/ so every metric in the README (and the dashboard's
Match Quality panel, via GET /evals/summary) is reproducible by re-running
this one script.

Usage:
    python -m evals.match_eval
"""

import json
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from agents.matcher import CandidatePair, MatchScore, get_profile, score_candidates  # noqa: E402
from db import SessionLocal  # noqa: E402
from models import EvalLabel, EvalLabelValue  # noqa: E402

GOOD_THRESHOLD = 6
K_VALUES = [5, 10, 20]

REPORT_DIR = Path(__file__).resolve().parent / "reports"
REPORT_PATH = REPORT_DIR / "match_eval_latest.md"
REPORT_JSON_PATH = REPORT_DIR / "match_eval_latest.json"


LabelMap = dict[tuple[int, int], EvalLabelValue]


def load_labeled_candidates(db) -> tuple[list[CandidatePair], LabelMap]:
    labels = db.query(EvalLabel).all()
    candidates = []
    label_map = {}
    for label in labels:
        mentor = get_profile(db, label.mentor_id)
        mentee = get_profile(db, label.mentee_id)
        candidates.append(CandidatePair(mentor=mentor, mentee=mentee))
        label_map[(label.mentor_id, label.mentee_id)] = label.label
    return candidates, label_map


def compute_metrics(scores: list[MatchScore], label_map: LabelMap) -> dict:
    rows = [
        {
            "mentor_id": s.mentor_id,
            "mentee_id": s.mentee_id,
            "score": s.score,
            "label": label_map[(s.mentor_id, s.mentee_id)],
        }
        for s in scores
    ]

    total = len(rows)
    correct = sum(
        1 for r in rows if (r["score"] >= GOOD_THRESHOLD) == (r["label"] == EvalLabelValue.good)
    )
    accuracy = correct / total if total else 0.0

    ranked = sorted(rows, key=lambda r: r["score"], reverse=True)
    precision_at_k = {}
    for k in K_VALUES:
        if len(ranked) < k:
            precision_at_k[k] = None
            continue
        top = ranked[:k]
        precision_at_k[k] = sum(1 for r in top if r["label"] == EvalLabelValue.good) / len(top)

    distribution: dict[int, dict[str, int]] = defaultdict(lambda: {"good": 0, "bad": 0})
    for r in rows:
        distribution[r["score"]][r["label"].value] += 1

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "good_threshold": GOOD_THRESHOLD,
        "total": total,
        "accuracy": accuracy,
        "precision_at_k": precision_at_k,
        "distribution": dict(sorted(distribution.items())),
    }


def render_report(metrics: dict) -> str:
    lines = [
        "# Match Eval Report",
        "",
        f"Generated: {metrics['generated_at']}",
        "",
        f"Labeled pairs scored: {metrics['total']}",
        f"Accuracy (score >= {GOOD_THRESHOLD} predicts \"good\"): {metrics['accuracy']:.1%}",
        "",
        "## Precision@k",
        "",
        "Of the top-k highest-scored labeled pairs, the fraction a human labeled \"good\".",
        "",
        "| k | precision |",
        "|---|---|",
    ]
    for k, v in metrics["precision_at_k"].items():
        if v is not None:
            lines.append(f"| {k} | {v:.1%} |")
        else:
            lines.append(f"| {k} | n/a (fewer than {k} labels) |")

    lines += ["", "## Score distribution", "", "| score | good | bad |", "|---|---|---|"]
    for score, counts in metrics["distribution"].items():
        lines.append(f"| {score} | {counts['good']} | {counts['bad']} |")

    return "\n".join(lines) + "\n"


def main() -> None:
    db = SessionLocal()
    try:
        candidates, label_map = load_labeled_candidates(db)
        if not candidates:
            print(
                "No eval_labels found. Run `python -m evals.seed_synthetic` then "
                "`python -m evals.label_pairs` to hand-label some pairs first."
            )
            return

        scores, _usage = score_candidates(candidates)
        metrics = compute_metrics(scores, label_map)
        report = render_report(metrics)

        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(report)
        REPORT_JSON_PATH.write_text(json.dumps(metrics, indent=2) + "\n")

        print(report)
        print(f"Report written to {REPORT_PATH}")
        print(f"JSON metrics written to {REPORT_JSON_PATH}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
