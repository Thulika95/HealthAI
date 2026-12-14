"""Headless smoke tests for the dashboard and analytics pages (Streamlit AppTest).

Each test points DATABASE_PATH at a temporary file, so the real database is never used.
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from database import db

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD = str(PROJECT_ROOT / "app.py")
ANALYTICS_PAGE = str(PROJECT_ROOT / "pages" / "3_Health_Analytics.py")
SAMPLE_LABEL = "Sample data (fictional)"


@pytest.fixture()
def temp_db(monkeypatch, tmp_path) -> Path:
    """Point the app at a throwaway database file."""
    path = tmp_path / "page_test.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    return path


def run_page(script_path: str) -> AppTest:
    """Run one page script and return the result."""
    app = AppTest.from_file(script_path, default_timeout=30)
    app.run()
    return app


def add_sample_record(path: Path) -> None:
    """Save one fictional record with a measurement."""
    db.init_database(path)
    db.create_record(
        "Morning check (fictional)",
        "Vitals",
        "2026-12-01",
        measurement_name="Weight",
        measurement_value=70,
        measurement_unit="kg",
        db_path=path,
    )


def test_dashboard_renders_with_empty_database(temp_db):
    app = run_page(DASHBOARD)
    assert not app.exception, [error.value for error in app.exception]
    assert "HealthAI" in app.title[0].value
    assert any("No records yet" in info.value for info in app.info)


def test_dashboard_shows_saved_record_count(temp_db):
    add_sample_record(temp_db)
    app = run_page(DASHBOARD)
    assert not app.exception, [error.value for error in app.exception]
    assert app.metric[0].label == "Saved records"
    assert app.metric[0].value == "1"


def test_analytics_page_empty_saved_records_shows_hint(temp_db):
    app = run_page(ANALYTICS_PAGE)
    assert not app.exception, [error.value for error in app.exception]
    assert any("No saved records" in info.value for info in app.info)


def test_analytics_page_with_saved_record(temp_db):
    add_sample_record(temp_db)
    app = run_page(ANALYTICS_PAGE)
    assert not app.exception, [error.value for error in app.exception]
    assert not any("No saved records" in info.value for info in app.info)


def test_analytics_page_sample_mode_is_labelled(temp_db):
    app = AppTest.from_file(ANALYTICS_PAGE, default_timeout=30)
    app.run()
    app.radio[0].set_value(SAMPLE_LABEL).run()
    assert not app.exception, [error.value for error in app.exception]
    assert any("fictional" in info.value.lower() for info in app.info)