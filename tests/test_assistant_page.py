"""Headless tests for the Health Assistant page (Streamlit AppTest). Fallback mode, no network."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from database import chat_db
from services import ai_service

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSISTANT_PAGE = str(PROJECT_ROOT / "pages" / "1_Health_Assistant.py")


@pytest.fixture()
def assistant_db(monkeypatch, tmp_path) -> Path:
    """A throwaway database, fallback mode, and a guard that blocks any real network call."""

    class Blocked:
        def open(self, *args, **kwargs):
            raise AssertionError("Tests must not use the network")

    path = tmp_path / "assistant_test.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    monkeypatch.setenv("AI_PROVIDER", "fallback")
    monkeypatch.setattr(ai_service, "_OPENER", Blocked())
    return path


def start_page() -> AppTest:
    app = AppTest.from_file(ASSISTANT_PAGE, default_timeout=30)
    app.run()
    return app


def test_assistant_page_renders_empty(assistant_db):
    app = start_page()
    assert not app.exception, [error.value for error in app.exception]
    assert "Health Assistant" in app.title[0].value
    assert any("built-in educational content" in info.value for info in app.info)


def test_assistant_page_answers_with_fallback_and_saves_history(assistant_db):
    app = start_page()
    app.chat_input[0].set_value("How much sleep do adults need?").run()
    assert not app.exception, [error.value for error in app.exception]
    messages = chat_db.list_chat_messages(db_path=assistant_db)
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[1]["source_kind"] == "fallback"
    assert "Sleep" in messages[1]["content"]


def test_assistant_page_shows_safety_message(assistant_db):
    app = start_page()
    app.chat_input[0].set_value("I feel suicidal").run()
    assert not app.exception, [error.value for error in app.exception]
    messages = chat_db.list_chat_messages(db_path=assistant_db)
    assert len(messages) == 2
    assert messages[1]["source_kind"] == "safety"