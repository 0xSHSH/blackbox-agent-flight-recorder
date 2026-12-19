"""Reset the database to a clean state for repeatable demos."""
from __future__ import annotations

from app.db.models import Base
from app.db.session import engine, init_db


def reset_database() -> None:
    Base.metadata.drop_all(bind=engine)
    init_db()


if __name__ == "__main__":
    reset_database()
    print("Database reset complete.")
