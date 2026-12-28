"""Headless smoke tests for the Health Records page. Temporary database only."""

from database import records_db

RECORDS_PAGE = "pages/2_Health_Records.py"


def test_records_page_shows_empty_state(signed_in):
    app = signed_in(RECORDS_PAGE)
    assert not app.exception, [error.value for error in app.exception]
    assert "Health Records" in app.title[0].value
    assert any("No records yet" in info.value for info in app.info)


def test_records_page_with_data_has_no_empty_state(signed_in, user):
    records_db.create_record(user["id"], "Sample walk (fictional)", "Exercise", "2026-12-01")
    app = signed_in(RECORDS_PAGE)
    assert not app.exception, [error.value for error in app.exception]
    assert not any("No records yet" in info.value for info in app.info)
