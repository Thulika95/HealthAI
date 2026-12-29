"""AI assistant service: safety check, provider selection, AI call and built-in fallback.

No Streamlit and no SQL here, so everything can be tested directly. The flow in
get_answer() is:
  1. validate the question
  2. self-harm phrases -> fixed support message (the question is NEVER sent to a provider)
  3. urgent-symptom phrases -> emergency notice is added in front of the answer
  4. try the configured AI provider; if it fails, use the built-in topics instead
  5. label every reply with where it came from (AI provider / built-in content / safety message)
"""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TOPICS_PATH = PROJECT_ROOT / "data" / "health_topics.json"
load_dotenv(PROJECT_ROOT / ".env")

MAX_QUESTION_CHARS = 1000
MAX_HISTORY_MESSAGES = 6
MAX_RESPONSE_BYTES = 1_000_000
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
GEMINI_TIMEOUT_SECONDS = 30
DEFAULT_OLLAMA_HOST = "http://localhost:11434"
OLLAMA_TIMEOUT_SECONDS = 120
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
GEMINI_MODEL_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")

FALLBACK_LABEL = "Built-in educational content (not AI-generated)"
SAFETY_LABEL = "Built-in safety message (not AI-generated)"

SYSTEM_PROMPT = (
    "You are HealthAI, an educational health-information assistant. Rules: "
    "give general educational information only; never diagnose and never say which condition "
    "a person has; never recommend, choose or dose specific medicines or treatments; do not claim "
    "certainty you do not have, and say when you are unsure; encourage people to ask a doctor or "
    "pharmacist about their own situation; if a message describes symptoms that could be urgent, "
    "tell the person to contact local emergency services; do not ask for names, ID numbers or other "
    "personal details; if you do not know something, say so instead of guessing. "
    "Keep answers under 250 words."
)

AI_FOOTER = (
    "\n\n_AI-generated answer. It can contain mistakes and is not medical advice. "
    "Please check important points with a healthcare professional._"
)
FALLBACK_FOOTER = (
    "\n\n_General educational information from HealthAI's built-in content. It is not medical "
    "advice and has not been reviewed by a clinician._"
)

URGENT_NOTICE = (
    "⚠️ **This may be an emergency.** If you or someone else has severe symptoms such as chest "
    "pain, trouble breathing, signs of a stroke, severe bleeding, loss of consciousness, a seizure, "
    "a possible overdose or poisoning, or a severe allergic reaction, contact your local emergency "
    "services immediately (for example 112 in India or the EU, 911 in the US, 999 in the UK). "
    "HealthAI cannot assess symptoms and is not a substitute for emergency care. This check is "
    "based on keywords, so it can also appear for general questions."
)
SELF_HARM_MESSAGE = (
    "I'm really sorry you are going through this. HealthAI is not able to help in a crisis, but "
    "people can.\n\nIf you might act on thoughts of harming yourself, or you are in immediate "
    "danger, contact your local emergency services now (for example 112 in India or the EU, 911 "
    "in the US, 999 in the UK). In India you can also call Tele-MANAS on 14416. If you can, reach out to someone you trust and try not to be "
    "alone. A doctor or a local crisis line can also help."
)

_URGENT_PATTERNS = [
    re.compile(pattern)
    for pattern in (
        r"\bchest (pain|pressure|tightness)\b",
        r"\b(can'?t|cannot|can not|unable to) breathe\b",
        r"\b(difficulty|trouble|struggling) (to )?breath(e|ing)\b",
        r"\bshort(ness)? of breath\b",
        r"\bheart attack\b",
        r"\bstroke\b",
        r"\bface (is )?droop(ing|s)?\b",
        r"\bslurred speech\b",
        r"\bsudden(ly)? (weakness|numbness|confusion|loss of vision)\b",
        r"\bsevere(ly)? bleeding\b",
        r"\b(won'?t|will not|doesn'?t|does not) stop bleeding\b",
        r"\b(coughing|vomiting) (up )?blood\b",
        r"\bunconscious\b",
        r"\bpassed out\b",
        r"\bnot responding\b",
        r"\bseizures?\b",
        r"\boverdos(e|ed|ing)\b",
        r"\bpoison(ed|ing)?\b",
        r"\banaphyla(xis|ctic)\b",
        r"\b(throat|tongue|face) (is )?swelling\b",
        r"\bswelling of (the )?(throat|tongue|face)\b",
    )
]
_SELF_HARM_PATTERNS = [
    re.compile(pattern)
    for pattern in (
        # includes common misspellings such as "sucidal", "sucide" and "suside"
        r"\bsu+(i[cs]*i?|[cs]+[ie]?)d(e|al|ial)\b",
        r"\b(feel(ing)?|want(ing)?|wanna|wish(ing)?)( like| to)? (die|dying|dieing)\b",
        r"\bwish i (was|were) dead\b",
        r"\bno reason to live\b",
        r"\bkill(ing)? myself\b",
        r"\bend(ing)? my (own )?life\b",
        r"\bwant to die\b",
        r"\bharm(ing)? myself\b",
        r"\bself[- ]?harm\b",
        r"\btake my own life\b",
        r"\bdon'?t want to (live|be alive)\b",
    )
]
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class QuestionError(ValueError):
    """The question is not acceptable. The message is safe to show to the user."""


class ProviderError(Exception):
    """An AI provider could not answer. The message is safe to show (it never contains the API key)."""


class TopicsError(Exception):
    """The built-in topics file is missing or invalid."""


@dataclass(frozen=True)
class EmergencyCheck:
    """Result of the safety check: category is 'urgent' or 'self_harm'."""

    category: str
    message: str


@dataclass(frozen=True)
class AssistantReply:
    """An answer plus everything the page needs to label it honestly."""

    text: str
    source_kind: str  # "ai", "fallback" or "safety"
    source_label: str
    note: str | None = None  # for example: why the AI provider was not used
    topic_id: str | None = None
    emergency_notice: str | None = None

    @property
    def display_text(self) -> str:
        """The text to show and save: emergency notice first (if any), then the answer."""
        if self.emergency_notice:
            return self.emergency_notice + "\n\n---\n\n" + self.text
        return self.text


# ---------- Question validation and safety check ----------

def validate_question(question) -> str:
    """Clean a question and make sure it is usable. Returns the cleaned text."""
    text = _CONTROL_CHARS.sub("", str(question or "")).strip()
    if not text:
        raise QuestionError("Please type a question.")
    if len(text) > MAX_QUESTION_CHARS:
        raise QuestionError(
            f"Questions can be at most {MAX_QUESTION_CHARS} characters (yours has {len(text)})."
        )
    return text


def check_emergency(text: str) -> EmergencyCheck | None:
    """Look for self-harm or urgent-symptom phrases. Self-harm is checked first."""
    normalized = text.lower().replace("’", "'").replace("‘", "'")
    if any(pattern.search(normalized) for pattern in _SELF_HARM_PATTERNS):
        return EmergencyCheck("self_harm", SELF_HARM_MESSAGE)
    if any(pattern.search(normalized) for pattern in _URGENT_PATTERNS):
        return EmergencyCheck("urgent", URGENT_NOTICE)
    return None


# ---------- Built-in topics (the fallback) ----------

def load_topics(path: str | Path = TOPICS_PATH) -> list[dict]:
    """Read and check the built-in topics file."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise TopicsError(f"Built-in topics file not found: {path}") from error
    except (OSError, ValueError) as error:
        raise TopicsError(f"Built-in topics file could not be read: {error}") from error

    topics = raw.get("topics") if isinstance(raw, dict) else None
    if not isinstance(topics, list) or not topics:
        raise TopicsError("Built-in topics file has no topics.")
    for topic in topics:
        valid = (
            isinstance(topic, dict)
            and all(key in topic for key in ("id", "title", "keywords", "summary"))
            and isinstance(topic["keywords"], list)
        )
        if not valid:
            raise TopicsError("Built-in topics file has an invalid entry.")
    return topics


def find_topic(question: str, topics: list[dict]) -> dict | None:
    """Return the topic whose keywords match the question best, or None (never a guess)."""
    text = question.lower().replace("’", "'")
    best_topic, best_score = None, 0
    for topic in topics:
        score = sum(
            1
            for keyword in topic["keywords"]
            if re.search(r"\b" + re.escape(str(keyword).lower()) + r"\b", text)
        )
        if score > best_score:
            best_topic, best_score = topic, score
    return best_topic


def format_topic(topic: dict) -> str:
    """Turn a topic into readable markdown text with the not-medical-advice footer."""
    lines = [f"**{topic['title']}**", "", topic["summary"]]
    points = topic.get("points") or []
    if points:
        lines += ["", "Common general points:", ""] + [f"- {point}" for point in points]
    care = topic.get("when_to_seek_care")
    if care:
        lines += ["", "**When to talk to a professional:**", "", care]
    return "\n".join(lines) + FALLBACK_FOOTER


def fallback_reply(
    question: str,
    topics: list[dict] | None = None,
    note: str | None = None,
    emergency_notice: str | None = None,
) -> AssistantReply:
    """Answer from the built-in topics. If nothing matches, say so instead of guessing."""
    try:
        topic_list = topics if topics is not None else load_topics()
    except TopicsError as error:
        return AssistantReply(
            text=f"Built-in educational content is unavailable: {error}",
            source_kind="fallback",
            source_label=FALLBACK_LABEL,
            note=note,
            emergency_notice=emergency_notice,
        )

    topic = find_topic(question, topic_list)
    if topic is None:
        titles = ", ".join(item["title"] for item in topic_list)
        text = (
            "I don't have built-in information about that topic, and I won't guess about health "
            f"matters. The built-in topics are: {titles}. For anything else, please ask a "
            "pharmacist, a doctor or a trusted health organisation. An AI provider can be "
            "connected in the .env file to answer a wider range of general questions."
        )
        topic_id = None
    else:
        text = format_topic(topic)
        topic_id = topic["id"]
    return AssistantReply(
        text=text,
        source_kind="fallback",
        source_label=FALLBACK_LABEL,
        note=note,
        topic_id=topic_id,
        emergency_notice=emergency_notice,
    )


# ---------- Network helper (the only code that talks to the internet) ----------

class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse HTTP redirects so an API key header can never be forwarded to another address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirectHandler())


def _describe_http_error(code: int) -> str:
    """Turn an HTTP status code into a plain message (never includes the API key)."""
    if code == 400:
        return "The AI service rejected the request (HTTP 400). Check the model name and settings in .env."
    if code in (401, 403):
        return f"The AI service rejected the API key or the request (HTTP {code}). Check the API key and model settings in .env."
    if code == 404:
        return "The model or endpoint was not found (HTTP 404). Check GEMINI_MODEL or OLLAMA_MODEL in .env."
    if code == 429:
        return "The rate limit or quota of the AI service was reached (HTTP 429). Try again later."
    if code >= 500:
        return f"The AI service had a problem (HTTP {code}). Try again later."
    return f"The AI service returned an unexpected status (HTTP {code})."


def _post_json(url: str, payload: dict, headers: dict, timeout: int) -> dict:
    """Send a JSON POST request and return the JSON answer as a dict.

    Every failure becomes a ProviderError with a plain-language message; the
    original error stays attached as the cause.
    """
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url, data=body, method="POST", headers={"Content-Type": "application/json", **headers}
    )
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as error:
        raise ProviderError(_describe_http_error(error.code)) from error
    except urllib.error.URLError as error:
        raise ProviderError(
            "Could not reach the AI service. Check your internet connection, or that Ollama is running."
        ) from error
    except TimeoutError as error:
        raise ProviderError("The AI service took too long to answer (timeout).") from error
    except OSError as error:
        raise ProviderError("A network error occurred while talking to the AI service.") from error

    if len(raw) > MAX_RESPONSE_BYTES:
        raise ProviderError("The AI service sent an unexpectedly large response.")
    try:
        data = json.loads(raw)
    except ValueError as error:
        raise ProviderError("The AI service sent an unreadable response.") from error
    if not isinstance(data, dict):
        raise ProviderError("The AI service sent an unexpected response.")
    return data


# ---------- Providers ----------

def _without_self_harm(messages: list[dict]) -> list[dict]:
    """Remove self-harm messages and the replies to them, so no provider ever receives them.

    The first answer to such a message is built in, but the exchange is saved in the chat
    history, so it has to be removed again every time history is prepared.
    """
    safe: list[dict] = []
    skip_reply = False
    for message in messages:
        if message["role"] == "user":
            emergency = check_emergency(message["content"])
            skip_reply = emergency is not None and emergency.category == "self_harm"
            if not skip_reply:
                safe.append(message)
        elif not skip_reply and SELF_HARM_MESSAGE not in message["content"]:
            safe.append(message)
    return safe


def recent_history(history) -> list[dict]:
    """Keep the last few valid messages that may be sent, starting with a user message."""
    cleaned = [
        {"role": item["role"], "content": str(item["content"]).strip()}
        for item in (history or [])
        if isinstance(item, dict)
        and item.get("role") in ("user", "assistant")
        and str(item.get("content", "")).strip()
    ]
    recent = _without_self_harm(cleaned)[-MAX_HISTORY_MESSAGES:]
    while recent and recent[0]["role"] != "user":
        recent.pop(0)
    return recent


class AIProvider:
    """Base class: every provider turns (question, history) into answer text."""

    name = "AI provider"
    is_remote = False
    privacy_note = ""

    @property
    def label(self) -> str:
        return f"AI provider: {self.name}"

    def configuration_problem(self) -> str | None:
        """Return a message if settings are missing or invalid, otherwise None."""
        return None

    def generate(self, question: str, history: list[dict]) -> str:
        raise NotImplementedError


class GeminiProvider(AIProvider):
    """Google's Gemini API (hosted, has a free tier; needs an API key)."""

    name = "Gemini"
    is_remote = True
    privacy_note = (
        "Google's documentation says prompts on its paid tier are not used to improve its products, "
        "so assume that free-tier prompts may be."
    )

    def __init__(self, api_key: str, model: str, timeout: int = GEMINI_TIMEOUT_SECONDS):
        self.api_key = (api_key or "").strip()
        self.model = (model or "").strip().removeprefix("models/")
        self.timeout = timeout

    @property
    def label(self) -> str:
        return f"AI provider: Gemini ({self.model})"

    def configuration_problem(self) -> str | None:
        if not self.api_key:
            return "GEMINI_API_KEY is not set in the .env file."
        if not GEMINI_MODEL_PATTERN.fullmatch(self.model):
            return (
                "GEMINI_MODEL is missing or invalid in the .env file. "
                "Choose a current free-tier model in Google AI Studio."
            )
        return None

    def generate(self, question: str, history: list[dict]) -> str:
        problem = self.configuration_problem()
        if problem:
            raise ProviderError(problem)
        contents = [
            {
                "role": "model" if item["role"] == "assistant" else "user",
                "parts": [{"text": item["content"]}],
            }
            for item in recent_history(history)
        ]
        contents.append({"role": "user", "parts": [{"text": question}]})
        payload = {
            "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": contents,
        }
        url = f"{GEMINI_BASE_URL}/{self.model}:generateContent"
        data = _post_json(url, payload, {"x-goog-api-key": self.api_key}, self.timeout)
        return _extract_gemini_text(data)


def _extract_gemini_text(data: dict) -> str:
    """Pull the answer text out of a Gemini response, or raise a clear error."""
    candidates = data.get("candidates") or []
    if not candidates or not isinstance(candidates[0], dict):
        block_reason = (data.get("promptFeedback") or {}).get("blockReason")
        detail = f" (blocked: {block_reason})" if block_reason else ""
        raise ProviderError(f"Gemini returned no answer{detail}.")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(part.get("text", "") for part in parts if isinstance(part, dict)).strip()
    if not text:
        raise ProviderError("Gemini returned an empty answer.")
    return text


class OllamaProvider(AIProvider):
    """A model served by Ollama (usually on this computer; free; no API key)."""

    name = "Ollama"

    def __init__(self, host: str, model: str, timeout: int = OLLAMA_TIMEOUT_SECONDS):
        self.host = (host or DEFAULT_OLLAMA_HOST).strip().rstrip("/")
        self.model = (model or "").strip()
        self.timeout = timeout

    @property
    def is_remote(self) -> bool:
        return (urllib.parse.urlparse(self.host).hostname or "") not in LOCAL_HOSTS

    @property
    def privacy_note(self) -> str:
        if self.is_remote:
            return "This Ollama server is not on this computer. Ask its operator how data is handled."
        return "Questions are answered by a model running on this computer."

    @property
    def label(self) -> str:
        place = "remote" if self.is_remote else "local"
        return f"AI provider: Ollama, {place} ({self.model})"

    def configuration_problem(self) -> str | None:
        parsed = urllib.parse.urlparse(self.host)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return "OLLAMA_HOST must be a web address starting with http:// or https://."
        if not self.model:
            return "OLLAMA_MODEL is not set in the .env file."
        return None

    def generate(self, question: str, history: list[dict]) -> str:
        problem = self.configuration_problem()
        if problem:
            raise ProviderError(problem)
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages += recent_history(history)
        messages.append({"role": "user", "content": question})
        payload = {"model": self.model, "messages": messages, "stream": False}
        data = _post_json(f"{self.host}/api/chat", payload, {}, self.timeout)
        text = str((data.get("message") or {}).get("content") or "").strip()
        if not text:
            raise ProviderError("Ollama returned an empty answer.")
        return text


@dataclass(frozen=True)
class ProviderSetup:
    """The provider chosen in .env (None means built-in content only) and any settings problem."""

    provider: AIProvider | None
    problem: str | None = None


def load_provider_setup() -> ProviderSetup:
    """Read AI_PROVIDER and related settings from the environment (.env)."""
    choice = os.getenv("AI_PROVIDER", "").strip().lower() or "fallback"
    if choice == "fallback":
        return ProviderSetup(None)
    if choice == "gemini":
        return ProviderSetup(
            GeminiProvider(os.getenv("GEMINI_API_KEY", ""), os.getenv("GEMINI_MODEL", ""))
        )
    if choice == "ollama":
        return ProviderSetup(
            OllamaProvider(os.getenv("OLLAMA_HOST", ""), os.getenv("OLLAMA_MODEL", ""))
        )
    return ProviderSetup(
        None,
        f"AI_PROVIDER is set to '{choice}', which is not supported. "
        "Use fallback, gemini or ollama. Built-in content is being used.",
    )


# ---------- The main entry point ----------

def get_answer(question, history, provider: AIProvider | None) -> AssistantReply:
    """Answer one question. Never raises for provider problems: it falls back and says why."""
    clean_question = validate_question(question)

    emergency = check_emergency(clean_question)
    if emergency is not None and emergency.category == "self_harm":
        return AssistantReply(
            text=emergency.message, source_kind="safety", source_label=SAFETY_LABEL
        )
    notice = emergency.message if emergency is not None else None

    note = None
    if provider is not None:
        try:
            answer = provider.generate(clean_question, history or [])
        except ProviderError as error:
            note = f"{provider.name} could not answer: {error} Showing built-in educational content instead."
        else:
            return AssistantReply(
                text=answer + AI_FOOTER,
                source_kind="ai",
                source_label=provider.label,
                emergency_notice=notice,
            )
    return fallback_reply(clean_question, note=note, emergency_notice=notice)