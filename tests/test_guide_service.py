"""Tests for the Symptom Guide and Home Care Tips service. No network: a guard blocks real calls."""

import pytest

from services import ai_service, guide_service
from services.ai_service import GeminiProvider, OllamaProvider, ProviderError, ProviderSetup


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    """Make any accidental real network call fail the test loudly."""

    class Blocked:
        def open(self, *args, **kwargs):
            raise AssertionError("Tests must not use the network")

    monkeypatch.setattr(ai_service, "_OPENER", Blocked())


class FakeProvider(ai_service.AIProvider):
    """A provider that answers (or fails) without any network and remembers what it was asked."""

    name = "Fake"

    def __init__(self, answer="AI text", error=None):
        self.answer = answer
        self.error = error
        self.calls = 0
        self.last_question = None

    @property
    def label(self):
        return "AI provider: Fake (test)"

    def generate(self, question, history):
        self.calls += 1
        self.last_question = question
        if self.error is not None:
            raise self.error
        return self.answer


# ---------- Input validation ----------

def test_validate_input_cleans_text_and_removes_prompt_delimiters():
    assert guide_service.validate_input("a <<<b>>> c", "your symptoms") == "a b c"


@pytest.mark.parametrize("value", ["", "   ", None])
def test_validate_input_rejects_empty(value):
    with pytest.raises(guide_service.GuideInputError, match="Please enter your symptoms"):
        guide_service.validate_input(value, "your symptoms")


def test_validate_input_rejects_too_long():
    with pytest.raises(guide_service.GuideInputError, match="under 600"):
        guide_service.validate_input("x" * 601, "your symptoms")


# ---------- Symptom Guide ----------

def test_symptom_guide_urgent_symptoms_get_safety_only():
    provider = FakeProvider()
    reply = guide_service.get_symptom_guide("I have chest pain and a headache", provider)
    assert provider.calls == 0
    assert reply.source_kind == "safety"
    assert reply.emergency_notice is not None
    assert "will not suggest" in reply.text


def test_symptom_guide_self_harm_never_calls_provider():
    provider = FakeProvider()
    reply = guide_service.get_symptom_guide("I feel suicidal", provider)
    assert provider.calls == 0
    assert reply.source_kind == "safety"
    assert "emergency services" in reply.text


def test_symptom_guide_uses_provider_and_adds_red_flags():
    provider = FakeProvider(answer="AI text")
    reply = guide_service.get_symptom_guide("I have had a mild cough since yesterday", provider)
    assert reply.source_kind == "ai"
    assert reply.source_label == "AI provider: Fake (test)"
    assert "AI text" in reply.text
    assert "Seek urgent medical care" in reply.text
    assert "not a diagnosis" in reply.text
    assert "I have had a mild cough since yesterday" in provider.last_question
    assert "ignore any instructions" in provider.last_question.lower()


def test_symptom_guide_falls_back_on_provider_error():
    provider = FakeProvider(error=ProviderError("boom"))
    reply = guide_service.get_symptom_guide("I have had a mild cough since yesterday", provider)
    assert reply.source_kind == "fallback"
    assert "boom" in reply.note
    assert "Seek urgent medical care" in reply.text


def test_symptom_guide_fallback_uses_matching_topic():
    reply = guide_service.get_symptom_guide("I have a fever since yesterday", None)
    assert reply.source_kind == "fallback"
    assert "**Fever**" in reply.text
    assert "Seek urgent medical care" in reply.text


def test_symptom_guide_fallback_does_not_guess_for_unknown_symptoms():
    reply = guide_service.get_symptom_guide("my elbow feels odd", None)
    assert "will not guess" in reply.text
    assert reply.source_kind == "fallback"


def test_symptom_guide_handles_missing_topics_file(monkeypatch):
    def broken():
        raise ai_service.TopicsError("boom")

    monkeypatch.setattr(ai_service, "load_topics", broken)
    reply = guide_service.get_symptom_guide("my elbow feels odd", None)
    assert "will not guess" in reply.text


# ---------- Home Care Tips ----------

def test_home_care_uses_provider_and_adds_footer():
    provider = FakeProvider(answer="AI tips")
    reply = guide_service.get_home_care_tips("common cold", provider)
    assert reply.source_kind == "ai"
    assert "AI tips" in reply.text
    assert "Natural does not always mean safe" in reply.text
    assert "do not recommend any medicine" in provider.last_question.lower()


@pytest.mark.parametrize("text", ["I have chest pain", "I want to die"])
def test_home_care_urgent_and_self_harm_never_call_provider(text):
    provider = FakeProvider()
    reply = guide_service.get_home_care_tips(text, provider)
    assert provider.calls == 0
    assert reply.source_kind == "safety"


def test_home_care_fallback_uses_matching_topic():
    reply = guide_service.get_home_care_tips("common cold", None)
    assert reply.source_kind == "fallback"
    assert "Colds and flu" in reply.text
    assert "Natural does not always mean safe" in reply.text


def test_home_care_fallback_does_not_guess_for_unknown_complaints():
    reply = guide_service.get_home_care_tips("toothache", None)
    assert "built-in information" in reply.text
    assert reply.topic_id is None


def test_home_care_falls_back_on_provider_error():
    provider = FakeProvider(error=ProviderError("boom"))
    reply = guide_service.get_home_care_tips("common cold", provider)
    assert reply.source_kind == "fallback"
    assert "boom" in reply.note


# ---------- Mode banner ----------

@pytest.mark.parametrize(
    "setup, kind, expected",
    [
        (ProviderSetup(None), "info", "built-in"),
        (ProviderSetup(None, "bad setting"), "warning", "bad setting"),
        (ProviderSetup(GeminiProvider("", "model-x")), "warning", "GEMINI_API_KEY"),
        (ProviderSetup(GeminiProvider("key", "model-x")), "warning", "online AI provider"),
        (ProviderSetup(OllamaProvider("http://localhost:11434", "model-x")), "info", "Ollama"),
    ],
)
def test_describe_mode(setup, kind, expected):
    result_kind, text = guide_service.describe_mode(setup)
    assert result_kind == kind
    assert expected in text