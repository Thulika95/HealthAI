"""Tests for the AI assistant service. No test touches the network: a guard makes any real call fail."""

import io
import urllib.error
from http.client import HTTPMessage

import pytest

from services import ai_service
from services.ai_service import GeminiProvider, OllamaProvider, ProviderError


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    """Make any accidental real network call fail the test loudly."""

    class Blocked:
        def open(self, *args, **kwargs):
            raise AssertionError("Tests must not use the network")

    monkeypatch.setattr(ai_service, "_OPENER", Blocked())


def fake_post(monkeypatch, response):
    """Replace the network helper with one that records its arguments and returns `response`."""
    calls = []

    def _fake(url, payload, headers, timeout):
        calls.append({"url": url, "payload": payload, "headers": headers, "timeout": timeout})
        return response

    monkeypatch.setattr(ai_service, "_post_json", _fake)
    return calls


class FakeProvider(ai_service.AIProvider):
    """A provider that answers (or fails) without any network."""

    name = "Fake"

    def __init__(self, answer="AI says hello", error=None):
        self.answer = answer
        self.error = error
        self.calls = 0

    @property
    def label(self):
        return "AI provider: Fake (test)"

    def generate(self, question, history):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.answer


# ---------- Question validation ----------

def test_validate_question_cleans_text():
    assert ai_service.validate_question("  hello\x00 world  ") == "hello world"


@pytest.mark.parametrize("value", ["", "   ", None])
def test_validate_question_rejects_empty(value):
    with pytest.raises(ai_service.QuestionError, match="(?i)type a question"):
        ai_service.validate_question(value)


def test_validate_question_rejects_too_long():
    with pytest.raises(ai_service.QuestionError, match="at most 1000"):
        ai_service.validate_question("x" * 1001)


# ---------- Safety check ----------

@pytest.mark.parametrize(
    "phrase",
    [
        "I have chest pain",
        "I can't breathe properly",
        "my father may be having a stroke",
        "she had a seizure",
        "he took an overdose of tablets",
        "my throat is swelling after eating nuts",
    ],
)
def test_urgent_symptoms_are_detected(phrase):
    result = ai_service.check_emergency(phrase)
    assert result is not None
    assert result.category == "urgent"
    assert "emergency" in result.message.lower()


@pytest.mark.parametrize(
    "phrase",
    ["I feel suicidal", "I want to die", "I keep thinking about self-harm", "I want to harm myself"],
)
def test_self_harm_is_detected(phrase):
    result = ai_service.check_emergency(phrase)
    assert result is not None
    assert result.category == "self_harm"
    assert "emergency services" in result.message


def test_self_harm_wins_over_urgent():
    result = ai_service.check_emergency("I have chest pain and I want to die")
    assert result.category == "self_harm"


@pytest.mark.parametrize(
    "question",
    [
        "How much sleep do adults need?",
        "What is hand hygiene?",
        "Tell me about healthy eating",
        "Why is exercise good for me?",
    ],
)
def test_ordinary_questions_are_not_flagged(question):
    assert ai_service.check_emergency(question) is None


def test_curly_apostrophe_is_handled():
    result = ai_service.check_emergency("I can\u2019t breathe")
    assert result is not None and result.category == "urgent"


# ---------- Built-in topics ----------

def test_topics_file_loads_and_is_valid():
    topics = ai_service.load_topics()
    ids = [topic["id"] for topic in topics]
    assert len(topics) >= 10
    assert len(ids) == len(set(ids))
    for topic in topics:
        assert topic["title"].strip()
        assert topic["summary"].strip()
        assert topic["keywords"]


def test_every_topic_has_care_guidance():
    for topic in ai_service.load_topics():
        assert topic.get("points"), topic["id"]
        assert topic.get("when_to_seek_care", "").strip(), topic["id"]


@pytest.mark.parametrize(
    "question, expected_id",
    [
        ("How much sleep should I get?", "sleep"),
        ("What is high blood pressure?", "blood-pressure"),
        ("How do I wash my hands properly?", "hand-hygiene"),
        ("Is it normal to have a fever?", "fever"),
    ],
)
def test_find_topic_matches_keywords(question, expected_id):
    topic = ai_service.find_topic(question, ai_service.load_topics())
    assert topic is not None
    assert topic["id"] == expected_id


def test_find_topic_returns_none_for_unknown():
    assert ai_service.find_topic("Explain quantum physics", ai_service.load_topics()) is None


def test_fallback_reply_for_known_topic():
    reply = ai_service.fallback_reply("How much sleep should I get?")
    assert reply.source_kind == "fallback"
    assert reply.source_label == ai_service.FALLBACK_LABEL
    assert reply.topic_id == "sleep"
    assert "Sleep" in reply.text
    assert "not medical advice" in reply.text


def test_fallback_reply_for_unknown_topic_does_not_guess():
    reply = ai_service.fallback_reply("Explain quantum physics")
    assert "built-in information" in reply.text
    assert reply.topic_id is None


def test_fallback_reply_when_topics_file_is_unavailable(monkeypatch):
    def broken_loader():
        raise ai_service.TopicsError("boom")

    monkeypatch.setattr(ai_service, "load_topics", broken_loader)
    reply = ai_service.fallback_reply("How much sleep should I get?")
    assert "unavailable" in reply.text
    assert reply.source_kind == "fallback"


@pytest.mark.parametrize(
    "content", [None, "not json at all", '{"topics": []}', '{"topics": [{"id": "x"}]}']
)
def test_load_topics_rejects_bad_files(tmp_path, content):
    path = tmp_path / "topics.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    with pytest.raises(ai_service.TopicsError):
        ai_service.load_topics(path)


# ---------- Provider settings ----------

def test_provider_setup_defaults_to_fallback(monkeypatch):
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    setup = ai_service.load_provider_setup()
    assert setup.provider is None and setup.problem is None
    monkeypatch.setenv("AI_PROVIDER", "fallback")
    setup = ai_service.load_provider_setup()
    assert setup.provider is None and setup.problem is None


def test_provider_setup_gemini(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "models/gemini-test")
    provider = ai_service.load_provider_setup().provider
    assert isinstance(provider, GeminiProvider)
    assert provider.model == "gemini-test"
    assert provider.label == "AI provider: Gemini (gemini-test)"
    assert provider.is_remote is True
    assert "Google" in provider.privacy_note


def test_provider_setup_ollama(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_HOST", "http://localhost:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "llama-test")
    provider = ai_service.load_provider_setup().provider
    assert isinstance(provider, OllamaProvider)
    assert provider.is_remote is False
    assert provider.configuration_problem() is None


def test_provider_setup_unknown_name(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "chatgpt")
    setup = ai_service.load_provider_setup()
    assert setup.provider is None
    assert "not supported" in setup.problem


@pytest.mark.parametrize(
    "key, model, expected",
    [
        ("", "gemini-test", "GEMINI_API_KEY"),
        ("key", "", "GEMINI_MODEL"),
        ("key", "bad model/../x", "GEMINI_MODEL"),
    ],
)
def test_gemini_configuration_problems(key, model, expected):
    assert expected in GeminiProvider(key, model).configuration_problem()


@pytest.mark.parametrize(
    "host, model, expected",
    [
        ("http://localhost:11434", "", "OLLAMA_MODEL"),
        ("file:///etc/passwd", "m", "OLLAMA_HOST"),
        ("localhost:11434", "m", "OLLAMA_HOST"),
    ],
)
def test_ollama_configuration_problems(host, model, expected):
    assert expected in OllamaProvider(host, model).configuration_problem()


# ---------- Provider calls (network replaced by a fake) ----------

def test_gemini_builds_request_and_parses_answer(monkeypatch):
    calls = fake_post(
        monkeypatch, {"candidates": [{"content": {"parts": [{"text": "Sleep helps recovery."}]}}]}
    )
    provider = GeminiProvider("test-key", "gemini-test")
    answer = provider.generate("How much sleep?", [])
    call = calls[0]
    assert answer == "Sleep helps recovery."
    assert call["url"].endswith("/gemini-test:generateContent")
    assert "test-key" not in call["url"]
    assert call["headers"]["x-goog-api-key"] == "test-key"
    assert "system_instruction" in call["payload"]
    assert call["payload"]["contents"][-1]["parts"][0]["text"] == "How much sleep?"


def test_gemini_history_starts_with_user_and_maps_roles(monkeypatch):
    calls = fake_post(monkeypatch, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})
    history = [
        {"role": "assistant", "content": "Hi"},
        {"role": "user", "content": "Q1"},
        {"role": "assistant", "content": "A1"},
    ]
    GeminiProvider("test-key", "gemini-test").generate("Q2", history)
    roles = [item["role"] for item in calls[0]["payload"]["contents"]]
    assert roles == ["user", "model", "user"]


@pytest.mark.parametrize(
    "response",
    [
        {"candidates": []},
        {"promptFeedback": {"blockReason": "SAFETY"}},
        {"candidates": [{"content": {"parts": [{"text": "  "}]}}]},
    ],
)
def test_gemini_unusable_answers_are_errors(monkeypatch, response):
    fake_post(monkeypatch, response)
    with pytest.raises(ProviderError):
        GeminiProvider("test-key", "gemini-test").generate("question", [])


def test_gemini_missing_configuration_is_an_error():
    with pytest.raises(ProviderError, match="GEMINI_API_KEY"):
        GeminiProvider("", "gemini-test").generate("question", [])


def test_ollama_builds_request_and_parses_answer(monkeypatch):
    calls = fake_post(monkeypatch, {"message": {"role": "assistant", "content": "Hello"}})
    provider = OllamaProvider("http://localhost:11434", "llama-test")
    answer = provider.generate("Hi there", [])
    call = calls[0]
    assert answer == "Hello"
    assert call["url"] == "http://localhost:11434/api/chat"
    assert call["payload"]["stream"] is False
    assert call["payload"]["messages"][0]["role"] == "system"
    assert call["payload"]["messages"][-1] == {"role": "user", "content": "Hi there"}


def test_ollama_empty_answer_is_an_error(monkeypatch):
    fake_post(monkeypatch, {"message": {"content": "  "}})
    with pytest.raises(ProviderError):
        OllamaProvider("http://localhost:11434", "llama-test").generate("question", [])


# ---------- The network helper ----------

class FakeResponse:
    def __init__(self, body: bytes):
        self._body = body

    def read(self, size=-1):
        return self._body if size < 0 else self._body[:size]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeOpener:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error

    def open(self, request, timeout=None):
        if self.error is not None:
            raise self.error
        return self.result


def http_error(code):
    return urllib.error.HTTPError("https://example.invalid", code, "msg", HTTPMessage(), io.BytesIO(b""))


@pytest.mark.parametrize(
    "code, expected",
    [(400, "HTTP 400"), (403, "API key"), (404, "not found"), (429, "rate limit"), (500, "had a problem")],
)
def test_post_json_maps_http_errors(monkeypatch, code, expected):
    monkeypatch.setattr(ai_service, "_OPENER", FakeOpener(error=http_error(code)))
    with pytest.raises(ProviderError, match=f"(?i){expected}"):
        ai_service._post_json("https://example.invalid", {}, {}, 5)


@pytest.mark.parametrize(
    "error, expected",
    [
        (urllib.error.URLError("down"), "Could not reach"),
        (TimeoutError(), "too long"),
        (ConnectionResetError(), "network error"),
    ],
)
def test_post_json_maps_network_errors(monkeypatch, error, expected):
    monkeypatch.setattr(ai_service, "_OPENER", FakeOpener(error=error))
    with pytest.raises(ProviderError, match=f"(?i){expected}"):
        ai_service._post_json("https://example.invalid", {}, {}, 5)


@pytest.mark.parametrize("body, expected", [(b"not json", "unreadable"), (b"[1, 2]", "unexpected")])
def test_post_json_rejects_bad_json(monkeypatch, body, expected):
    monkeypatch.setattr(ai_service, "_OPENER", FakeOpener(result=FakeResponse(body)))
    with pytest.raises(ProviderError, match=expected):
        ai_service._post_json("https://example.invalid", {}, {}, 5)


def test_post_json_success(monkeypatch):
    monkeypatch.setattr(ai_service, "_OPENER", FakeOpener(result=FakeResponse(b'{"ok": true}')))
    assert ai_service._post_json("https://example.invalid", {"a": 1}, {}, 5) == {"ok": True}


def test_redirects_are_not_followed():
    handler = ai_service._NoRedirectHandler()
    assert handler.redirect_request(None, None, 302, "Found", {}, "https://example.invalid") is None


# ---------- get_answer ----------

def test_get_answer_uses_provider():
    provider = FakeProvider()
    reply = ai_service.get_answer("How much sleep do adults need?", [], provider)
    assert reply.source_kind == "ai"
    assert reply.source_label == "AI provider: Fake (test)"
    assert "AI says hello" in reply.text
    assert "AI-generated" in reply.text


def test_get_answer_falls_back_when_provider_fails():
    provider = FakeProvider(error=ProviderError("boom"))
    reply = ai_service.get_answer("How much sleep do adults need?", [], provider)
    assert reply.source_kind == "fallback"
    assert reply.topic_id == "sleep"
    assert "boom" in reply.note
    assert "built-in" in reply.note.lower()


def test_get_answer_without_provider_uses_fallback():
    reply = ai_service.get_answer("How much sleep do adults need?", [], None)
    assert reply.source_kind == "fallback"
    assert reply.note is None


def test_get_answer_urgent_adds_notice_but_still_answers():
    provider = FakeProvider()
    reply = ai_service.get_answer("I have chest pain. Can you explain blood pressure?", [], provider)
    assert reply.emergency_notice is not None
    assert reply.source_kind == "ai"
    assert reply.display_text.startswith(reply.emergency_notice)


def test_get_answer_self_harm_never_calls_provider():
    provider = FakeProvider(error=AssertionError("must not be called"))
    reply = ai_service.get_answer("I feel suicidal", [], provider)
    assert provider.calls == 0
    assert reply.source_kind == "safety"
    assert reply.source_label == ai_service.SAFETY_LABEL
    assert "emergency" in reply.text.lower()


def test_get_answer_rejects_invalid_question():
    with pytest.raises(ai_service.QuestionError):
        ai_service.get_answer("", [], None)


def test_recent_history_limits_and_starts_with_user():
    history = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"} for i in range(9)]
    result = ai_service.recent_history(history)
    assert len(result) == 5
    assert result[0] == {"role": "user", "content": "m4"}


def test_recent_history_ignores_bad_entries():
    history = [
        None,
        {"role": "system", "content": "x"},
        {"role": "user", "content": "  "},
        {"role": "user"},
        {"role": "user", "content": "ok"},
    ]
    assert ai_service.recent_history(history) == [{"role": "user", "content": "ok"}]