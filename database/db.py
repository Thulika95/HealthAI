"""SQLite data-access layer. This is the ONLY module that contains SQL.

Pages and services call the functions here and never write SQL themselves.
Every value from the user is passed as a bound parameter (:name or ?), never
pasted into the SQL text, which prevents SQL injection.
"""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from dotenv import load_dotenv

from utils.validators import (
    validate_date_filter,
    validate_record_id,
    validate_record_input,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = PROJECT_ROOT / "database" / "schema.sql"
DEFAULT_DATABASE_PATH = "data/healthai.db"

# Read DATABASE_PATH from .env (if the file exists) so every page sees it.
load_dotenv(PROJECT_ROOT / ".env")


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is safe to show to the user."""


def get_database_path() -> Path:
    """Return the database file path from DATABASE_PATH, or the default."""
    configured = os.getenv("DATABASE_PATH", "").strip() or DEFAULT_DATABASE_PATH
    path = Path(configured)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


@contextmanager
def get_connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Open a connection, then commit on success, roll back on error, and always close.

    Use it like:  with get_connection(path) as connection: connection.execute(...)
    """
    path = Path(db_path) if db_path is not None else get_database_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path)
    except (OSError, sqlite3.Error) as error:
        raise DatabaseError(f"Cannot open the database at {path}: {error}") from error

    try:
        connection.row_factory = sqlite3.Row  # rows behave like dictionaries
        connection.execute("PRAGMA foreign_keys = ON")  # enforce relationships (used later)
        yield connection
        connection.commit()
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Database operation failed: {error}") from error
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_database(db_path: str | Path | None = None) -> None:
    """Create the database file and tables if they do not exist yet. Safe to call repeatedly."""
    try:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    except OSError as error:
        raise DatabaseError(f"Cannot read the schema file {SCHEMA_PATH}: {error}") from error
    with get_connection(db_path) as connection:
        connection.executescript(schema_sql)


def create_record(
    title,
    category,
    record_date,
    notes=None,
    measurement_name=None,
    measurement_value=None,
    measurement_unit=None,
    db_path: str | Path | None = None,
) -> int:
    """Validate and insert a health record. Returns the new record's id."""
    clean = validate_record_input(
        title, category, record_date, notes, measurement_name, measurement_value, measurement_unit
    )
    with get_connection(db_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO health_records
                (title, category, record_date, notes,
                 measurement_name, measurement_value, measurement_unit)
            VALUES
                (:title, :category, :record_date, :notes,
                 :measurement_name, :measurement_value, :measurement_unit)
            """,
            clean,
        )
        return cursor.lastrowid


def get_record(record_id, db_path: str | Path | None = None) -> dict | None:
    """Return one record as a dict, or None if the id does not exist."""
    record_id = validate_record_id(record_id)
    with get_connection(db_path) as connection:
        row = connection.execute(
            "SELECT * FROM health_records WHERE id = ?", (record_id,)
        ).fetchone()
        return dict(row) if row else None


def list_records(
    category: str | None = None,
    start_date=None,
    end_date=None,
    db_path: str | Path | None = None,
) -> list[dict]:
    """Return records (newest date first), optionally filtered by category and date range."""
    conditions: list[str] = []
    params: dict = {}
    if category:
        conditions.append("category = :category")
        params["category"] = category
    if start_date is not None:
        conditions.append("record_date >= :start_date")
        params["start_date"] = validate_date_filter(start_date, "Start date")
    if end_date is not None:
        conditions.append("record_date <= :end_date")
        params["end_date"] = validate_date_filter(end_date, "End date")

    # Only fixed text that WE wrote is joined into the SQL. Every value travels in params.
    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    query = "SELECT * FROM health_records " + where_clause + " ORDER BY record_date DESC, id DESC"

    with get_connection(db_path) as connection:
        return [dict(row) for row in connection.execute(query, params).fetchall()]


def count_records(db_path: str | Path | None = None) -> int:
    """Return how many records are stored."""
    with get_connection(db_path) as connection:
        return connection.execute("SELECT COUNT(*) FROM health_records").fetchone()[0]


def update_record(
    record_id,
    title,
    category,
    record_date,
    notes=None,
    measurement_name=None,
    measurement_value=None,
    measurement_unit=None,
    db_path: str | Path | None = None,
) -> bool:
    """Validate and update a record. Returns True if it existed, False if the id was not found."""
    record_id = validate_record_id(record_id)
    clean = validate_record_input(
        title, category, record_date, notes, measurement_name, measurement_value, measurement_unit
    )
    with get_connection(db_path) as connection:
        cursor = connection.execute(
            """
            UPDATE health_records
            SET title = :title,
                category = :category,
                record_date = :record_date,
                notes = :notes,
                measurement_name = :measurement_name,
                measurement_value = :measurement_value,
                measurement_unit = :measurement_unit,
                updated_at = datetime('now')
            WHERE id = :record_id
            """,
            {**clean, "record_id": record_id},
        )
        return cursor.rowcount > 0


def delete_record(record_id, db_path: str | Path | None = None) -> bool:
    """Delete one record. Returns True if it existed, False if the id was not found."""
    record_id = validate_record_id(record_id)
    with get_connection(db_path) as connection:
        cursor = connection.execute("DELETE FROM health_records WHERE id = ?", (record_id,))
        return cursor.rowcount > 0


def delete_all_records(db_path: str | Path | None = None) -> int:
    """Delete every health record. Returns how many were deleted."""
    with get_connection(db_path) as connection:
        cursor = connection.execute("DELETE FROM health_records")
        return cursor.rowcount