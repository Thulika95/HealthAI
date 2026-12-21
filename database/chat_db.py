"""Chat history storage. SQL lives in the database package, next to db.py.

The conversation is stored as plain text in the same local SQLite file as the
health records. Use delete_all_chat_messages() to remove it.
"""

from pathlib import Path

from database.db import get_connection
from utils.validators import ValidationError

VALID_SOURCE_KINDS = ("ai", "fallback", "safety")
MAX_CONTENT_CHARS = 10_000
MAX_LABEL_CHARS = 200
MAX_LIST_LIMIT = 1000


def _clean_content(value, name: str, errors: list[str]) -> str:
    """Trim a text value and record a problem if it is empty or too long."""
    text = value.strip() if isinstance(value, str) else ""
    if not text:
        errors.append(f"{name} is required.")
    elif len(text) > MAX_CONTENT_CHARS:
        errors.append(f"{name} must be at most {MAX_CONTENT_CHARS} characters.")
    return text


def add_chat_exchange(
    question,
    answer,
    source_kind=None,
    source_label=None,
    db_path: str | Path | None = None,
) -> tuple[int, int]:
    """Save a question and its answer together (both or neither). Returns the two new ids."""
    errors: list[str] = []
    clean_question = _clean_content(question, "Question", errors)
    clean_answer = _clean_content(answer, "Answer", errors)
    if source_kind is not None and source_kind not in VALID_SOURCE_KINDS:
        errors.append("Source kind must be one of: " + ", ".join(VALID_SOURCE_KINDS) + ".")
    clean_label = None
    if source_label is not None:
        clean_label = str(source_label).strip()[:MAX_LABEL_CHARS] or None
    if errors:
        raise ValidationError(errors)

    with get_connection(db_path) as connection:
        user_cursor = connection.execute(
            "INSERT INTO chat_messages (role, content) VALUES ('user', ?)", (clean_question,)
        )
        assistant_cursor = connection.execute(
            "INSERT INTO chat_messages (role, content, source_kind, source_label) "
            "VALUES ('assistant', ?, ?, ?)",
            (clean_answer, source_kind, clean_label),
        )
        return user_cursor.lastrowid, assistant_cursor.lastrowid


def list_chat_messages(limit: int = 50, db_path: str | Path | None = None) -> list[dict]:
    """Return the latest `limit` messages, oldest first."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIST_LIMIT:
        raise ValidationError([f"Limit must be a whole number between 1 and {MAX_LIST_LIMIT}."])
    with get_connection(db_path) as connection:
        rows = connection.execute(
            """
            SELECT id, role, content, source_kind, source_label, created_at
            FROM (SELECT * FROM chat_messages ORDER BY id DESC LIMIT :limit)
            ORDER BY id ASC
            """,
            {"limit": limit},
        ).fetchall()
        return [dict(row) for row in rows]


def count_chat_messages(db_path: str | Path | None = None) -> int:
    """Return how many chat messages are stored."""
    with get_connection(db_path) as connection:
        return connection.execute("SELECT COUNT(*) FROM chat_messages").fetchone()[0]


def delete_all_chat_messages(db_path: str | Path | None = None) -> int:
    """Delete the whole saved conversation. Returns how many messages were deleted."""
    with get_connection(db_path) as connection:
        return connection.execute("DELETE FROM chat_messages").rowcount