"""Headless smoke tests that run a Streamlit page with Streamlit's AppTest.

Each test points DATABASE_PATH at a temporary file, so the real database is never used.
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from database import db

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RECORDS_PAGE = str(PROJECT_ROOT / "pages" / "2_Health_Records.py")


@pytest.fixture()
def temp_db(monkeypatch, tmp_path) -> Path:
    """Point the app at a throwaway database file."""
    path = tmp_path / "page_test.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    return path


def run_records_page() -> AppTest:
    """Run the Health Records page once and return the result."""
    app = AppTest.from_file(RECORDS_PAGE, default_timeout=30)
    app.run()
    return app


def test_records_page_shows_empty_state(temp_db):
    app = run_records_page()
    assert not app.exception, [error.value for error in app.exception]
    assert "Health Records" in app.title[0].value
    assert any("No records yet" in info.value for info in app.info)


def test_records_page_with_data_has_no_empty_state(temp_db):
    db.init_database(temp_db)
    db.create_record("Sample walk (fictional)", "Exercise", "2026-12-01", db_path=temp_db)
    app = run_records_page()
    assert not app.exception, [error.value for error in app.exception]
    assert not any("No records yet" in info.value for info in app.info)