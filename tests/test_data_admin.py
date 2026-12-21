"""Tests for the privacy helpers (database/data_admin.py). Temporary databases only."""

from pathlib import Path

import pytest

from database import chat_db, data_admin, db


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "privacy_test.db"
    db.init_database(path)
    return path


def add_sample_data(path: Path) -> None:
    """Two fictional records and one fictional chat exchange."""
    db.create_record("Record one (fictional)", "Vitals", "2026-12-01", db_path=path)
    db.create_record("Record two (fictional)", "Exercise", "2026-12-02", db_path=path)
    chat_db.add_chat_exchange("A question", "An answer", "fallback", db_path=path)


def test_summary_of_empty_database(db_path):
    summary = data_admin.get_data_summary(db_path)
    assert summary["health_records"] == 0
    assert summary["chat_messages"] == 0
    assert summary["database_path"] == str(db_path)
    assert summary["database_size_bytes"] > 0


def test_summary_counts_records_and_messages(db_path):
    add_sample_data(db_path)
    summary = data_admin.get_data_summary(db_path)
    assert summary["health_records"] == 2
    assert summary["chat_messages"] == 2


def test_delete_all_data_removes_everything(db_path):
    add_sample_data(db_path)
    result = data_admin.delete_all_data(db_path)
    assert result == {"health_records": 2, "chat_messages": 2, "compacted": True}
    assert db.count_records(db_path=db_path) == 0
    assert chat_db.count_chat_messages(db_path=db_path) == 0


def test_delete_all_data_restarts_ids(db_path):
    first_id = db.create_record("Before (fictional)", "Vitals", "2026-12-01", db_path=db_path)
    data_admin.delete_all_data(db_path)
    second_id = db.create_record("After (fictional)", "Vitals", "2026-12-01", db_path=db_path)
    assert first_id == 1
    assert second_id == 1


def test_delete_all_data_on_empty_database_is_safe(db_path):
    result = data_admin.delete_all_data(db_path)
    assert result == {"health_records": 0, "chat_messages": 0, "compacted": True}


def test_deleted_text_is_removed_from_the_database_file(db_path):
    marker = "ZZZ-unique-marker-12345"
    db.create_record(marker, "Vitals", "2026-12-01", db_path=db_path)
    assert marker.encode() in db_path.read_bytes()
    data_admin.delete_all_data(db_path)
    assert marker.encode() not in db_path.read_bytes()