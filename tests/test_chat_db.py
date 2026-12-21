"""Tests for chat history storage (database/chat_db.py). Uses temporary databases only."""

import sqlite3
from pathlib import Path

import pytest

from database import chat_db, db
from utils.validators import ValidationError


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "chat_test.db"
    db.init_database(path)
    return path


def test_chat_table_is_created(db_path):
    connection = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    finally:
        connection.close()
    assert "chat_messages" in tables


def test_exchange_is_saved_and_listed_in_order(db_path):
    chat_db.add_chat_exchange("Q1", "A1", "fallback", "Built-in", db_path=db_path)
    chat_db.add_chat_exchange("Q2", "A2", "ai", "AI provider: Fake", db_path=db_path)
    messages = chat_db.list_chat_messages(db_path=db_path)
    assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant"]
    assert [m["content"] for m in messages] == ["Q1", "A1", "Q2", "A2"]
    assert messages[1]["source_kind"] == "fallback"
    assert messages[1]["source_label"] == "Built-in"
    assert messages[0]["source_kind"] is None


def test_list_limit_keeps_latest_in_order(db_path):
    for number in (1, 2, 3):
        chat_db.add_chat_exchange(f"q{number}", f"a{number}", "fallback", db_path=db_path)
    messages = chat_db.list_chat_messages(limit=3, db_path=db_path)
    assert [m["content"] for m in messages] == ["a2", "q3", "a3"]


@pytest.mark.parametrize(
    "question, answer, kind",
    [
        ("", "answer", "fallback"),
        ("question", "   ", "fallback"),
        ("question", "answer", "weird"),
        ("x" * 10_001, "answer", "ai"),
    ],
)
def test_invalid_exchange_is_rejected(db_path, question, answer, kind):
    with pytest.raises(ValidationError):
        chat_db.add_chat_exchange(question, answer, kind, db_path=db_path)
    assert chat_db.count_chat_messages(db_path=db_path) == 0


@pytest.mark.parametrize("limit", [0, 1001, "5"])
def test_invalid_limit_is_rejected(db_path, limit):
    with pytest.raises(ValidationError):
        chat_db.list_chat_messages(limit=limit, db_path=db_path)


def test_delete_all_chat_messages(db_path):
    chat_db.add_chat_exchange("Q1", "A1", "fallback", db_path=db_path)
    chat_db.add_chat_exchange("Q2", "A2", "fallback", db_path=db_path)
    assert chat_db.delete_all_chat_messages(db_path=db_path) == 4
    assert chat_db.count_chat_messages(db_path=db_path) == 0


def test_hostile_text_is_stored_safely(db_path):
    hostile = "x'); DROP TABLE chat_messages; --"
    chat_db.add_chat_exchange(hostile, "answer", "fallback", db_path=db_path)
    assert chat_db.count_chat_messages(db_path=db_path) == 2
    assert chat_db.list_chat_messages(db_path=db_path)[0]["content"] == hostile