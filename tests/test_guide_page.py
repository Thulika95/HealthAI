"""Headless tests for the Health Guides page (Streamlit AppTest). Built-in mode, no network."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from services import ai_service

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GUIDES_PAGE = str(PROJECT_ROOT / "pages" / "5_Health_Guides.py")


@pytest.fixture(autouse=True)
def guides_env(monkeypatch, tmp_path):
    """Built-in mode, a throwaway database path, and a guard against real network calls."""

    class Blocked:
        def open(self, *args, **kwargs):
            raise AssertionError("Tests must not use the network")

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "guides_test.db"))
    monkeypatch.setenv("AI_PROVIDER", "fallback")
    monkeypatch.setattr(ai_service, "_OPENER", Blocked())


def start_page() -> AppTest:
    app = AppTest.from_file(GUIDES_PAGE, default_timeout=30)
    app.run()
    return app


def test_guides_page_renders():
    app = start_page()
    assert not app.exception, [error.value for error in app.exception]
    assert "Health Guides" in app.title[0].value
    assert any("built-in guidance" in info.value for info in app.info)


def test_symptom_guide_runs_in_built_in_mode():
    app = start_page()
    app.text_area[0].set_value("I have a fever since yesterday")
    app.button[0].click().run()
    assert not app.exception, [error.value for error in app.exception]
    reply = app.session_state["result_symptom"]
    assert reply.source_kind == "fallback"
    assert "Fever" in reply.text


def test_symptom_guide_empty_input_shows_error():
    app = start_page()
    app.button[0].click().run()
    assert not app.exception, [error.value for error in app.exception]
    assert any("Please enter your symptoms" in error.value for error in app.error)


def test_home_care_tips_run_in_built_in_mode():
    app = start_page()
    app.text_area[1].set_value("common cold")
    app.button[1].click().run()
    assert not app.exception, [error.value for error in app.exception]
    reply = app.session_state["result_care"]
    assert reply.source_kind == "fallback"
    assert "Colds and flu" in reply.text