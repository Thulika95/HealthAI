"""Headless tests for the Privacy and Data page. Temporary database only."""

import pytest

from database import chat_store, records_db, user_data

PRIVACY_PAGE = "pages/6_Privacy_and_Data.py"


@pytest.fixture()
def seeded(user) -> int:
    records_db.create_record(user["id"], "Sample record (fictional)", "Vitals", "2026-12-01")
    chat_store.add_chat_exchange(user["id"], "A question", "An answer", "fallback")
    return user["id"]


def test_privacy_page_shows_counts(signed_in, seeded):
    app = signed_in(PRIVACY_PAGE)
    assert not app.exception, [error.value for error in app.exception]
    assert app.metric[0].label == "Health records"
    assert app.metric[0].value == "1"
    assert app.metric[1].value == "2"


def test_privacy_page_deletes_everything_after_confirmation(signed_in, seeded):
    app = signed_in(PRIVACY_PAGE)
    app.text_input(key="delete_data_confirm").set_value("DELETE").run()
    app.button(key="delete_data").click().run()
    assert not app.exception, [error.value for error in app.exception]
    assert user_data.export_user_data(seeded) == {"health_records": [], "chat_messages": []}


def test_privacy_page_resets_demo_data(signed_in, seeded):
    app = signed_in(PRIVACY_PAGE)
    app.checkbox(key="reset_confirm").check().run()
    app.button(key="reset").click().run()
    assert not app.exception, [error.value for error in app.exception]
    assert len(records_db.list_records(seeded)) > 1
    assert chat_store.list_chat_messages(seeded) == []
