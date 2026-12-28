"""Cloud demo mode, identifier blocking and AI usage limits. Fictional data only."""

import pytest
from streamlit.testing.v1 import AppTest

from database import chat_store, records_db
from services import ai_service, privacy_service, usage_service

ASSISTANT = "pages/1_Health_Assistant.py"
REPORTS = "pages/4_Medical_Reports.py"


class FakeProvider(ai_service.AIProvider):
    name = "Fake"
    is_remote = True
    privacy_note = ""
    label = "Fake provider"

    def __init__(self):
        self.calls = 0

    def configuration_problem(self):
        return None

    def generate(self, question, history):
        self.calls += 1
        return "answer"


def markers(app: AppTest) -> str:
    return " ".join(info.value for info in app.info)


@pytest.mark.parametrize("mode", ["", "cloud", "typo"])
def test_cloud_mode_offers_samples_and_no_upload(signed_in, monkeypatch, mode):
    monkeypatch.setenv("APP_MODE", mode)
    app = signed_in(REPORTS)
    assert not app.exception, [error.value for error in app.exception]
    assert not app.get("file_uploader")
    assert "upload is switched off" in markers(app)
    assert "FICTIONAL SAMPLE" in app.text_area[0].value


def test_local_mode_keeps_upload(signed_in):
    assert signed_in(REPORTS).get("file_uploader")


@pytest.mark.parametrize(
    "text",
    [
        "write to someone@example.com",
        "call 98765 43210",
        "number 1234 5678 9012",
        "DOB: 01/02/1990",
        "My name is Sample Person",
        "MRN: A12345",
        "ABCDE1234F",
    ],
)
def test_obvious_identifiers_are_found(text):
    assert privacy_service.find_identifiers(text)


@pytest.mark.parametrize(
    "text",
    [
        "How much sleep do adults need?",
        "blood pressure 120/80 on 2026-12-01",
        "I walked 10000 steps and drank 2000 ml",
        "What is a patient id card?",
    ],
)
def test_ordinary_text_is_allowed(text):
    assert privacy_service.find_identifiers(text) == []


def test_assistant_does_not_save_identifiers(signed_in, user):
    app = signed_in(ASSISTANT)
    app.chat_input[0].set_value("My name is Sample Person, how do I sleep?").run()
    assert any("Not saved or sent" in error.value for error in app.error)
    assert chat_store.list_chat_messages(user["id"]) == []


def test_identifiers_never_hide_safety_help(signed_in):
    app = signed_in(ASSISTANT)
    app.chat_input[0].set_value("My name is X and I feel suicidal").run()
    assert ai_service.SELF_HARM_MESSAGE in [error.value for error in app.error]


def test_records_page_refuses_identifiers(signed_in, user):
    app = signed_in("pages/2_Health_Records.py")
    next(box for box in app.text_input if box.label.startswith("Title")).set_value("someone@example.com")
    next(button for button in app.button if "Add" in button.label or "Save" in button.label).click().run()
    assert any("Not saved or sent" in error.value for error in app.error)
    assert records_db.list_records(user["id"]) == []


def test_per_user_limit_falls_back_and_spares_other_users(user, monkeypatch):
    monkeypatch.setenv("AI_LIMIT_PER_MINUTE", "2")
    inner = FakeProvider()
    mine = usage_service.LimitedProvider(inner, user["id"])
    for _ in range(2):
        assert ai_service.get_answer("question", [], mine).source_kind == "ai"
    refused = ai_service.get_answer("question", [], mine)
    assert refused.source_kind == "fallback" and "wait a minute" in refused.note
    assert inner.calls == 2
    assert usage_service.LimitedProvider(inner, user["id"] + 1).generate("q", []) == "answer"


def test_global_limit_and_daily_limit_survive_minute_window(user, monkeypatch):
    now = [1_000_000.0]
    monkeypatch.setattr(usage_service.time, "time", lambda: now[0])
    monkeypatch.setenv("AI_LIMIT_PER_DAY", "2")
    provider = usage_service.LimitedProvider(FakeProvider(), user["id"])
    for _ in range(2):
        provider.generate("q", [])
        now[0] += 120  # past the minute window, inside the day window
    with pytest.raises(ai_service.ProviderError, match="daily"):
        provider.generate("q", [])
    monkeypatch.setenv("AI_LIMIT_GLOBAL_PER_DAY", "2")
    with pytest.raises(ai_service.ProviderError, match="demo"):
        usage_service.LimitedProvider(FakeProvider(), user["id"] + 1).generate("q", [])


def test_safety_messages_do_not_use_the_limit(user, monkeypatch):
    monkeypatch.setenv("AI_LIMIT_PER_MINUTE", "1")
    inner = FakeProvider()
    provider = usage_service.LimitedProvider(inner, user["id"])
    assert ai_service.get_answer("I feel suicidal", [], provider).source_kind == "safety"
    assert provider.generate("q", []) == "answer" and inner.calls == 1
