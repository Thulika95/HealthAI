"""Self-harm messages must never be sent to an AI provider, including as chat history."""

import json

import pytest

from services import ai_service

# Fictional test phrases only.
SENSITIVE = "I want to die"
ORDINARY = "How much sleep do adults need?"


def exchange(question: str, answer: str) -> list[dict]:
    return [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]


@pytest.fixture()
def sent(monkeypatch) -> list[str]:
    """Capture the exact request body for a provider. Nothing goes over the network."""
    bodies: list[str] = []

    def fake_post(url, payload, headers, timeout):
        bodies.append(json.dumps(payload, ensure_ascii=False))
        return {
            "candidates": [{"content": {"parts": [{"text": "ok"}]}}],  # Gemini shape
            "message": {"content": "ok"},  # Ollama shape
        }

    monkeypatch.setattr(ai_service, "_post_json", fake_post)
    return bodies


@pytest.mark.parametrize(
    "provider",
    [
        ai_service.GeminiProvider("test-key", "gemini-test"),
        ai_service.OllamaProvider("http://localhost:11434", "test-model"),
    ],
    ids=["gemini", "ollama"],
)
@pytest.mark.parametrize("phrase", [SENSITIVE, "I don’t want to be alive", "I feel suicidal"])
def test_self_harm_history_is_not_sent(sent, provider, phrase):
    history = exchange(phrase, ai_service.SELF_HARM_MESSAGE) + exchange("Earlier question", "Earlier answer")
    ai_service.get_answer(ORDINARY, history, provider)
    assert len(sent) == 1
    assert phrase not in sent[0]
    assert "really sorry" not in sent[0]
    assert "Earlier question" in sent[0] and "Earlier answer" in sent[0]


def test_orphaned_support_message_is_removed():
    history = [{"role": "assistant", "content": ai_service.SELF_HARM_MESSAGE}]
    history += exchange("Earlier question", "Earlier answer")
    assert ai_service.recent_history(history) == exchange("Earlier question", "Earlier answer")


def test_older_safe_messages_fill_the_window():
    safe = [m for n in range(3) for m in exchange(f"q{n}", f"a{n}")]
    history = safe + exchange(SENSITIVE, ai_service.SELF_HARM_MESSAGE)
    assert ai_service.recent_history(history) == safe


def test_unanswered_sensitive_message_does_not_drop_the_next_question():
    history = [{"role": "user", "content": SENSITIVE}, {"role": "user", "content": "Safe question"}]
    assert ai_service.recent_history(history) == [{"role": "user", "content": "Safe question"}]


@pytest.mark.parametrize(
    "phrase",
    ["I am feeling sucidal", "i feel suidial", "i feel suidal", "i feel sucide", "im feeling sucidial", "i want to commit suside",
     "i want die", "feeling to die", "i feel like dying", "i wish i was dead"],
)
def test_misspelt_and_informal_phrases_never_reach_a_provider(sent, phrase):
    provider = ai_service.GeminiProvider("test-key", "gemini-test")
    assert ai_service.get_answer(phrase, [], provider).source_kind == "safety"
    assert sent == []


@pytest.mark.parametrize("text", ["I want to diet", "Does pain subside?", "What is a suede allergy?"])
def test_ordinary_text_is_not_flagged(text):
    assert ai_service.check_emergency(text) is None
