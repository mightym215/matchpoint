"""Generate synthetic mentor/mentee profiles so the matcher and eval harness
can run before real cohort members sign up. No real student data — ever.

Usage:
    python -m evals.seed_synthetic
    python -m evals.seed_synthetic --mentors 25 --mentees 25
    python -m evals.seed_synthetic --reset   # wipe existing synthetic users first
"""

import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from db import SessionLocal  # noqa: E402
from models import EvalLabel, Pair, Profile, Role, User  # noqa: E402

SYNTHETIC_DOMAIN = "synthetic.matchpoint.dev"
DEFAULT_SEED = 1337

INTERESTS = [
    "machine learning",
    "robotics",
    "web development",
    "data science",
    "cybersecurity",
    "product management",
    "research",
    "open source",
    "embedded systems",
    "UI/UX design",
    "cloud infrastructure",
    "competitive programming",
    "entrepreneurship",
    "game development",
    "computer vision",
]
MAJORS = [
    "Computer Science",
    "Computer Engineering",
    "Electrical Engineering",
    "Data Science",
    "Information Sciences and Technology",
]
MENTOR_YEARS = ["Senior", "Graduate Student", "Alumni"]
MENTEE_YEARS = ["Freshman", "Sophomore", "Junior"]
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday"]
SLOTS = ["morning", "afternoon", "evening"]

MENTOR_GOAL_TEMPLATES = [
    "Help a mentee break into {interest} through resume review and mock interviews.",
    "Share what I wish I knew starting out in {interest} at a company like this.",
    "Give a mentee an honest picture of day-to-day work in {interest}.",
]
MENTEE_GOAL_TEMPLATES = [
    "Land an internship in {interest}.",
    "Build a strong foundation in {interest} through guided projects.",
    "Figure out if a career in {interest} is the right fit for me.",
    "Get feedback on side projects related to {interest}.",
]
BIO_TEMPLATES = [
    "{major} student who spends free time tinkering with {interest} projects.",
    "Studying {major}, most excited about {interest}.",
    "{major} scholar exploring {interest} through coursework and clubs.",
]

FIRST_NAMES = [
    "Ava", "Liam", "Noah", "Emma", "Olivia", "Ethan", "Sophia", "Mason",
    "Isabella", "Lucas", "Mia", "James", "Amara", "Kwame", "Priya", "Wei",
    "Diego", "Fatima", "Yuki", "Omar",
]
LAST_NAMES = [
    "Johnson", "Williams", "Brown", "Garcia", "Miller", "Davis", "Rodriguez",
    "Martinez", "Chen", "Patel", "Kim", "Nguyen", "Okafor", "Silva", "Osei",
]


def _random_availability(rng: random.Random) -> dict:
    days = rng.sample(DAYS, k=rng.randint(2, 4))
    return {day: rng.sample(SLOTS, k=rng.randint(1, 2)) for day in days}


def _make_user_and_profile(rng: random.Random, index: int, role: Role) -> tuple[User, Profile]:
    name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
    email = f"{role.value}{index:02d}@{SYNTHETIC_DOMAIN}"
    interests = rng.sample(INTERESTS, k=rng.randint(2, 4))
    major = rng.choice(MAJORS)
    year = rng.choice(MENTOR_YEARS if role == Role.mentor else MENTEE_YEARS)
    goal_templates = MENTOR_GOAL_TEMPLATES if role == Role.mentor else MENTEE_GOAL_TEMPLATES
    goals = rng.choice(goal_templates).format(interest=rng.choice(interests))
    bio = rng.choice(BIO_TEMPLATES).format(major=major, interest=rng.choice(interests))
    availability = _random_availability(rng)

    user = User(role=role, name=name, email=email, active=True)
    profile = Profile(
        interests=interests, goals=goals, availability=availability, major=major, year=year, bio=bio
    )
    return user, profile


def reset_synthetic() -> int:
    db = SessionLocal()
    try:
        synthetic_ids = [
            u.id for u in db.query(User).filter(User.email.like(f"%@{SYNTHETIC_DOMAIN}")).all()
        ]
        if not synthetic_ids:
            return 0

        db.query(EvalLabel).filter(
            EvalLabel.mentor_id.in_(synthetic_ids) | EvalLabel.mentee_id.in_(synthetic_ids)
        ).delete(synchronize_session=False)
        db.query(Pair).filter(
            Pair.mentor_id.in_(synthetic_ids) | Pair.mentee_id.in_(synthetic_ids)
        ).delete(synchronize_session=False)
        db.query(Profile).filter(Profile.user_id.in_(synthetic_ids)).delete(synchronize_session=False)
        db.query(User).filter(User.id.in_(synthetic_ids)).delete(synchronize_session=False)
        db.commit()
        return len(synthetic_ids)
    finally:
        db.close()


def seed(mentors: int, mentees: int, seed: int) -> None:
    rng = random.Random(seed)
    db = SessionLocal()
    try:
        for i in range(1, mentors + 1):
            user, profile = _make_user_and_profile(rng, i, Role.mentor)
            db.add(user)
            db.flush()
            profile.user_id = user.id
            db.add(profile)
        for i in range(1, mentees + 1):
            user, profile = _make_user_and_profile(rng, i, Role.mentee)
            db.add(user)
            db.flush()
            profile.user_id = user.id
            db.add(profile)
        db.commit()
        total = mentors + mentees
        print(f"Seeded {total} synthetic profiles ({mentors} mentors, {mentees} mentees).")
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mentors", type=int, default=25)
    parser.add_argument("--mentees", type=int, default=25)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--reset", action="store_true", help="Delete existing synthetic users first"
    )
    args = parser.parse_args()

    if args.reset:
        removed = reset_synthetic()
        print(f"Removed {removed} existing synthetic users (and their profiles/pairs/labels).")

    seed(args.mentors, args.mentees, args.seed)


if __name__ == "__main__":
    main()
