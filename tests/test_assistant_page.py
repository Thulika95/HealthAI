"""Headless tests for the Health Assistant page (Streamlit AppTest). Fallback mode, no network."""

import pytest

from database import chat_store
from services import ai_service

ASSISTANT_PAGE = "pages/1_Health_Assistant.py"


@pytest.fixture()
def assistant_db(monkeypatch, user, signed_in):
    """A throwaway database, fallback mode, and a guard that blocks any real network call."""

    class Blocked:
        def open(self, *args, **kwargs):
            raise AssertionError("Tests must not use the network")

    monkeypatch.setattr(ai_service, "_OPENER", Blocked())
    return lambda: signed_in(ASSISTANT_PAGE), user["id"]


def test_assistant_page_renders_empty(assistant_db):
    start_page, user_id = assistant_db
    app = start_page()
    assert not app.exception, [error.value for error in app.exception]
    assert "Health Assistant" in app.title[0].value
    assert any("built-in educational content" in info.value for info in app.info)


def test_assistant_page_answers_with_fallback_and_saves_history(assistant_db):
    start_page, user_id = assistant_db
    app = start_page()
    app.chat_input[0].set_value("How much sleep do adults need?").run()
    assert not app.exception, [error.value for error in app.exception]
    messages = chat_store.list_chat_messages(user_id)
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[1]["source_kind"] == "fallback"
    assert "Sleep" in messages[1]["content"]


def test_assistant_page_shows_safety_message(assistant_db):
    start_page, user_id = assistant_db
    app = start_page()
    app.chat_input[0].set_value("I feel suicidal").run()
    assert not app.exception, [error.value for error in app.exception]
    messages = chat_store.list_chat_messages(user_id)
    assert len(messages) == 2
    assert messages[1]["source_kind"] == "safety"