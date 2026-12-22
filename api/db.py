import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

load_dotenv()


def database_url(url: str | None = None) -> str:
    """Name the Postgres driver outright. SQLAlchemy 2.1 changed which one plain
    postgresql:// means, and hosts hand out URLs without it."""
    url = url or os.getenv("DATABASE_URL") or "sqlite:///./matchpoint.db"
    for plain in ("postgresql://", "postgres://"):
        if url.startswith(plain):
            return "postgresql+psycopg2://" + url.removeprefix(plain)
    return url


DATABASE_URL = database_url()

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
