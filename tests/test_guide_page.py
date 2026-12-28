"""Headless tests for the Health Guides page (Streamlit AppTest). Built-in mode, no network."""

import pytest

from services import ai_service

GUIDES_PAGE = "pages/5_Health_Guides.py"


@pytest.fixture(autouse=True)
def guides_env(monkeypatch, signed_in):
    """Built-in mode, a throwaway database path, and a guard against real network calls."""

    class Blocked:
        def open(self, *args, **kwargs):
            raise AssertionError("Tests must not use the network")

    monkeypatch.setattr(ai_service, "_OPENER", Blocked())
    return lambda: signed_in(GUIDES_PAGE)


def test_guides_page_renders(guides_env):
    app = guides_env()
    assert not app.exception, [error.value for error in app.exception]
    assert "Health Guides" in app.title[0].value
    assert any("built-in guidance" in info.value for info in app.info)


def test_symptom_guide_runs_in_built_in_mode(guides_env):
    app = guides_env()
    app.text_area[0].set_value("I have a fever since yesterday")
    app.button[0].click().run()
    assert not app.exception, [error.value for error in app.exception]
    reply = app.session_state["result_symptom"]
    assert reply.source_kind == "fallback"
    assert "Fever" in reply.text


def test_symptom_guide_empty_input_shows_error(guides_env):
    app = guides_env()
    app.button[0].click().run()
    assert not app.exception, [error.value for error in app.exception]
    assert any("Please enter your symptoms" in error.value for error in app.error)


def test_home_care_tips_run_in_built_in_mode(guides_env):
    app = guides_env()
    app.text_area[1].set_value("common cold")
    app.button[1].click().run()
    assert not app.exception, [error.value for error in app.exception]
    reply = app.session_state["result_care"]
    assert reply.source_kind == "fallback"
    assert "Colds and flu" in reply.text