"""Database configuration and session management using SQLAlchemy with SQLite."""

import os
from pathlib import Path
from typing import Generator

from dotenv import load_dotenv
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session, declarative_base, sessionmaker

# Load environment variables from backend/.env if present
BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=BACKEND_DIR / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./campusquery.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)

if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        """Ensure SQLite enforces foreign key constraints and cascade deletes."""
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_schema_migrations(target_engine=None) -> None:
    """Safely add new columns to existing SQLite tables without losing data."""
    eng = target_engine or engine
    inspector = inspect(eng)
    if "unanswered_questions" not in inspector.get_table_names():
        return

    existing_cols = {col["name"] for col in inspector.get_columns("unanswered_questions")}
    migrations = []
    if "status" not in existing_cols:
        migrations.append(
            "ALTER TABLE unanswered_questions ADD COLUMN status VARCHAR(32) NOT NULL DEFAULT 'pending'"
        )
    if "reviewed_by" not in existing_cols:
        migrations.append(
            "ALTER TABLE unanswered_questions ADD COLUMN reviewed_by INTEGER"
        )
    if "reviewed_at" not in existing_cols:
        migrations.append(
            "ALTER TABLE unanswered_questions ADD COLUMN reviewed_at DATETIME"
        )

    if not migrations:
        return

    with eng.begin() as conn:
        for stmt in migrations:
            conn.execute(text(stmt))
        if "status" not in existing_cols:
            conn.execute(
                text("UPDATE unanswered_questions SET status = 'resolved' WHERE resolved = 1")
            )
