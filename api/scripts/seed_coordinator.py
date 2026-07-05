"""Bootstrap the first coordinator account, since coordinators are normally
created by redeeming an invite code that only another coordinator can issue.

Usage:
    python -m scripts.seed_coordinator "Jane Doe" jane@example.com
"""

import secrets
import sys

sys.path.insert(0, __file__.rsplit("/scripts/", 1)[0])

from db import SessionLocal
from models import Role, User


def seed_coordinator(name: str, email: str) -> None:
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == email).first()
        if existing is not None:
            print(f"User with email {email} already exists (id={existing.id}).")
            return

        token = secrets.token_urlsafe(32)
        user = User(role=Role.coordinator, name=name, email=email, auth_token=token)
        db.add(user)
        db.commit()
        db.refresh(user)

        print(f"Coordinator created: id={user.id} email={user.email}")
        print(f"Bearer token (save this, it is not shown again): {token}")
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python -m scripts.seed_coordinator <name> <email>")
        raise SystemExit(1)
    seed_coordinator(sys.argv[1], sys.argv[2])
