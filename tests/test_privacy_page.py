"""Headless tests for the Privacy and Data page (Streamlit AppTest). Temporary database only."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from database import chat_db, db

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PRIVACY_PAGE = str(PROJECT_ROOT / "pages" / "6_Privacy_and_Data.py")


@pytest.fixture()
def seeded_db(monkeypatch, tmp_path) -> Path:
    """A throwaway database holding one fictional record and one chat exchange."""
    path = tmp_path / "privacy_page_test.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    db.init_database(path)
    db.create_record("Sample record (fictional)", "Vitals", "2026-12-01", db_path=path)
    chat_db.add_chat_exchange("A question", "An answer", "fallback", db_path=path)
    return path


def test_privacy_page_shows_counts(seeded_db):
    app = AppTest.from_file(PRIVACY_PAGE, default_timeout=30)
    app.run()
    assert not app.exception, [error.value for error in app.exception]
    assert app.metric[0].label == "Health records"
    assert app.metric[0].value == "1"
    assert app.metric[1].value == "2"


def test_privacy_page_deletes_everything_after_confirmation(seeded_db):
    app = AppTest.from_file(PRIVACY_PAGE, default_timeout=30)
    app.run()
    app.text_input[0].set_value("DELETE").run()
    app.button[0].click().run()
    assert not app.exception, [error.value for error in app.exception]
    assert db.count_records(db_path=seeded_db) == 0
    assert chat_db.count_chat_messages(db_path=seeded_db) == 0