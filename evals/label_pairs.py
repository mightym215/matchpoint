"""Interactive CLI to hand-label mentor/mentee pairs, bootstrapping the
eval_labels table the eval harness (match_eval.py) scores against.

Candidates are built with the same deterministic availability prefilter the
matcher agent uses, then shuffled so the labeling set isn't biased toward
"obviously good" pairs. The LLM is never consulted here — these are meant to
be independent human judgments to score the matcher against.

Usage:
    python -m evals.label_pairs
    python -m evals.label_pairs --labeler "Michael" --count 50
"""

import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from agents.matcher import (  # noqa: E402
    ProfileSnapshot,
    build_candidate_pairs,
    get_profile,
    get_users_with_profiles,
)
from db import SessionLocal  # noqa: E402
from models import EvalLabel, EvalLabelValue, Role  # noqa: E402


def _already_labeled(db) -> set[tuple[int, int]]:
    return {(label.mentor_id, label.mentee_id) for label in db.query(EvalLabel).all()}


def _print_pair(mentor: ProfileSnapshot, mentee: ProfileSnapshot) -> None:
    print("-" * 70)
    print(f"MENTOR #{mentor.user_id}  {mentor.name}  ({mentor.major}, {mentor.year})")
    print(f"  interests:    {', '.join(mentor.interests)}")
    print(f"  goals:        {mentor.goals}")
    print(f"  availability: {mentor.availability}")
    print()
    print(f"MENTEE #{mentee.user_id}  {mentee.name}  ({mentee.major}, {mentee.year})")
    print(f"  interests:    {', '.join(mentee.interests)}")
    print(f"  goals:        {mentee.goals}")
    print(f"  availability: {mentee.availability}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labeler", default="michael")
    parser.add_argument(
        "--count", type=int, default=50, help="Max new labels to record this session"
    )
    parser.add_argument("--seed", type=int, default=7, help="Shuffle seed for pair ordering")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        mentor_users = get_users_with_profiles(db, Role.mentor)
        mentee_users = get_users_with_profiles(db, Role.mentee)
        if not mentor_users or not mentee_users:
            print("No mentor/mentee profiles found. Run `python -m evals.seed_synthetic` first.")
            return

        mentors = [get_profile(db, u.id) for u in mentor_users]
        mentees = [get_profile(db, u.id) for u in mentee_users]

        candidates = build_candidate_pairs(mentors, mentees)
        rng = random.Random(args.seed)
        rng.shuffle(candidates)

        labeled = _already_labeled(db)
        done = 0

        for candidate in candidates:
            if done >= args.count:
                break
            key = (candidate.mentor.user_id, candidate.mentee.user_id)
            if key in labeled:
                continue

            _print_pair(candidate.mentor, candidate.mentee)
            answer = input("\nGood match? [g]ood / [b]ad / [s]kip / [q]uit: ").strip().lower()
            if answer == "q":
                break
            if answer in ("", "s"):
                continue
            if answer not in ("g", "b"):
                print("Please enter g, b, s, or q.")
                continue

            notes = input("Notes (optional): ").strip()
            db.add(
                EvalLabel(
                    mentor_id=key[0],
                    mentee_id=key[1],
                    label=EvalLabelValue.good if answer == "g" else EvalLabelValue.bad,
                    labeler=args.labeler,
                    notes=notes,
                )
            )
            db.commit()
            labeled.add(key)
            done += 1
            print(f"Labeled {done}/{args.count}.\n")

        print(f"Done. {done} new label(s) recorded this session.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
