"""Headless smoke tests for the dashboard and analytics pages (Streamlit AppTest).

Each test uses a temporary database and a signed-in test user, so the real database is never used.
"""

from pathlib import Path

from database import records_db

DASHBOARD = "app.py"
ANALYTICS_PAGE = "pages/3_Health_Analytics.py"
SAMPLE_LABEL = "Sample data (fictional)"


def add_sample_record(account: dict) -> None:
    """Save one fictional record with a measurement."""
    records_db.create_record(
        account["id"],
        "Morning check (fictional)",
        "Vitals",
        "2026-12-01",
        measurement_name="Weight",
        measurement_value=70,
        measurement_unit="kg",
    )


def test_dashboard_renders_with_empty_database(signed_in):
    app = signed_in(DASHBOARD)
    assert not app.exception, [error.value for error in app.exception]
    assert "HealthAI" in app.title[0].value
    assert any("No records yet" in info.value for info in app.info)


def test_dashboard_shows_saved_record_count(signed_in, user):
    add_sample_record(user)
    app = signed_in(DASHBOARD)
    assert not app.exception, [error.value for error in app.exception]
    assert app.metric[0].label == "Saved records"
    assert app.metric[0].value == "1"


def test_analytics_page_empty_saved_records_shows_hint(signed_in):
    app = signed_in(ANALYTICS_PAGE)
    assert not app.exception, [error.value for error in app.exception]
    assert any("No saved records" in info.value for info in app.info)


def test_analytics_page_with_saved_record(signed_in, user):
    add_sample_record(user)
    app = signed_in(ANALYTICS_PAGE)
    assert not app.exception, [error.value for error in app.exception]
    assert not any("No saved records" in info.value for info in app.info)


def test_analytics_page_sample_mode_is_labelled(signed_in):
    app = signed_in(ANALYTICS_PAGE)
    app.radio[0].set_value(SAMPLE_LABEL).run()
    assert not app.exception, [error.value for error in app.exception]
    assert any("fictional" in info.value.lower() for info in app.info)