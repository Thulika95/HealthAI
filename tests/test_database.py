"""Tests for the SQLite data-access layer (database/db.py).

Every test uses a temporary database in pytest's tmp_path folder, so the real
database in data/ is never touched.
"""

import sqlite3
from datetime import date
from pathlib import Path

import pytest

from database import db
from utils.validators import ValidationError

# Fictional sample data only.
VALID_RECORD = {
    "title": "Morning blood pressure (fictional)",
    "category": "Vitals",
    "record_date": "2026-12-01",
    "notes": "Fictional sample entry.",
    "measurement_name": "Systolic BP",
    "measurement_value": 120,
    "measurement_unit": "mmHg",
}

INVALID_CASES = {
    "empty title": {"title": ""},
    "blank title": {"title": "   "},
    "title too long": {"title": "x" * 101},
    "unknown category": {"category": "Nonsense"},
    "impossible date": {"record_date": "2026-13-45"},
    "text instead of date": {"record_date": "next Tuesday"},
    "date before 1900": {"record_date": "1800-01-01"},
    "non-numeric value": {"measurement_value": "abc"},
    "NaN value": {"measurement_value": float("nan")},
    "value without name": {"measurement_name": ""},
    "name without value": {"measurement_value": None},
    "notes too long": {"notes": "x" * 2001},
}


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    """A fresh, empty, initialised database file in a temporary folder."""
    path = tmp_path / "test_healthai.db"
    db.init_database(path)
    return path


def add_record(db_path: Path, **overrides) -> int:
    """Insert a record built from VALID_RECORD, with optional field overrides."""
    values = {**VALID_RECORD, **overrides}
    return db.create_record(**values, db_path=db_path)


def test_init_database_creates_file_and_table(tmp_path):
    path = tmp_path / "new.db"
    assert not path.exists()
    db.init_database(path)
    assert path.exists()
    connection = sqlite3.connect(path)
    try:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
    finally:
        connection.close()
    assert "health_records" in tables


def test_init_database_twice_keeps_existing_data(db_path):
    record_id = add_record(db_path)
    db.init_database(db_path)
    assert db.get_record(record_id, db_path=db_path) is not None


def test_create_and_get_record(db_path):
    record_id = add_record(db_path)
    record = db.get_record(record_id, db_path=db_path)
    assert record["title"] == VALID_RECORD["title"]
    assert record["category"] == "Vitals"
    assert record["record_date"] == "2026-12-01"
    assert record["measurement_value"] == 120.0
    assert record["measurement_unit"] == "mmHg"
    assert record["created_at"]


def test_record_is_saved_to_disk(db_path):
    """Read the file with a brand-new connection to prove the data really persisted."""
    add_record(db_path)
    connection = sqlite3.connect(db_path)
    try:
        count = connection.execute("SELECT COUNT(*) FROM health_records").fetchone()[0]
    finally:
        connection.close()
    assert count == 1


def test_get_missing_record_returns_none(db_path):
    assert db.get_record(9999, db_path=db_path) is None


def test_empty_database_returns_empty_list_and_zero(db_path):
    assert db.list_records(db_path=db_path) == []
    assert db.count_records(db_path=db_path) == 0


def test_list_records_newest_first(db_path):
    add_record(db_path, title="Oldest", record_date="2026-01-01")
    add_record(db_path, title="Newest", record_date="2026-12-01")
    add_record(db_path, title="Middle", record_date="2026-06-01")
    titles = [record["title"] for record in db.list_records(db_path=db_path)]
    assert titles == ["Newest", "Middle", "Oldest"]


def test_list_records_filters(db_path):
    add_record(db_path, title="A", category="Vitals", record_date="2026-01-10")
    add_record(db_path, title="B", category="Lab Result", record_date="2026-02-10")
    add_record(db_path, title="C", category="Vitals", record_date="2026-03-10")

    by_category = db.list_records(category="Vitals", db_path=db_path)
    assert {record["title"] for record in by_category} == {"A", "C"}

    by_dates = db.list_records(start_date="2026-02-01", end_date="2026-03-01", db_path=db_path)
    assert [record["title"] for record in by_dates] == ["B"]

    combined = db.list_records(category="Vitals", start_date=date(2026, 2, 1), db_path=db_path)
    assert [record["title"] for record in combined] == ["C"]


def test_update_record(db_path):
    record_id = add_record(db_path)
    changed = db.update_record(
        record_id,
        title="Updated title",
        category="Exercise",
        record_date="2026-12-02",
        db_path=db_path,
    )
    assert changed is True
    record = db.get_record(record_id, db_path=db_path)
    assert record["title"] == "Updated title"
    assert record["category"] == "Exercise"
    assert record["record_date"] == "2026-12-02"
    assert record["notes"] is None
    assert record["measurement_value"] is None


def test_update_missing_record_returns_false(db_path):
    assert db.update_record(9999, **VALID_RECORD, db_path=db_path) is False


def test_delete_record(db_path):
    record_id = add_record(db_path)
    assert db.delete_record(record_id, db_path=db_path) is True
    assert db.get_record(record_id, db_path=db_path) is None


def test_delete_missing_record_returns_false(db_path):
    assert db.delete_record(9999, db_path=db_path) is False


def test_delete_all_records(db_path):
    for number in range(3):
        add_record(db_path, title=f"Record {number}")
    assert db.delete_all_records(db_path=db_path) == 3
    assert db.count_records(db_path=db_path) == 0
    assert db.list_records(db_path=db_path) == []


@pytest.mark.parametrize(
    "overrides", list(INVALID_CASES.values()), ids=list(INVALID_CASES.keys())
)
def test_invalid_input_is_rejected_and_nothing_is_saved(db_path, overrides):
    with pytest.raises(ValidationError):
        add_record(db_path, **overrides)
    assert db.count_records(db_path=db_path) == 0


def test_invalid_update_leaves_record_unchanged(db_path):
    record_id = add_record(db_path)
    with pytest.raises(ValidationError):
        db.update_record(record_id, **{**VALID_RECORD, "title": ""}, db_path=db_path)
    assert db.get_record(record_id, db_path=db_path)["title"] == VALID_RECORD["title"]


def test_sql_injection_text_is_stored_safely(db_path):
    hostile = "x'); DROP TABLE health_records; --"
    record_id = add_record(db_path, title=hostile, notes=hostile)
    assert db.get_record(record_id, db_path=db_path)["title"] == hostile
    assert db.count_records(db_path=db_path) == 1
    assert db.list_records(category=hostile, db_path=db_path) == []


def test_database_errors_are_wrapped(db_path):
    with pytest.raises(db.DatabaseError):
        with db.get_connection(db_path) as connection:
            connection.execute("SELECT * FROM table_that_does_not_exist")


def test_database_path_from_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "custom.db"))
    assert db.get_database_path() == tmp_path / "custom.db"

    monkeypatch.setenv("DATABASE_PATH", "data/other.db")
    assert db.get_database_path() == db.PROJECT_ROOT / "data" / "other.db"

    monkeypatch.delenv("DATABASE_PATH")
    assert db.get_database_path() == db.PROJECT_ROOT / "data" / "healthai.db"


@pytest.mark.parametrize("bad_id", ["1", True, 0, None])
def test_invalid_record_id_is_rejected(db_path, bad_id):
    with pytest.raises(ValidationError):
        db.get_record(bad_id, db_path=db_path)
    with pytest.raises(ValidationError):
        db.delete_record(bad_id, db_path=db_path)