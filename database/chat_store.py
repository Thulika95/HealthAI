"""Chat history that belongs to a user. Every query filters on user_id."""

from sqlalchemy import delete, insert, select

from database.chat_db import MAX_LABEL_CHARS, MAX_LIST_LIMIT, VALID_SOURCE_KINDS, _clean_content
from database.engine import transaction
from database.models import chat_messages as chat
from utils.validators import ValidationError, validate_record_id


def add_chat_exchange(
    user_id, question, answer, source_kind=None, source_label=None, url: str | None = None
) -> None:
    """Save a question and its answer together (both or neither)."""
    user_id = validate_record_id(user_id)
    errors: list[str] = []
    question = _clean_content(question, "Question", errors)
    answer = _clean_content(answer, "Answer", errors)
    if source_kind is not None and source_kind not in VALID_SOURCE_KINDS:
        errors.append("Source kind must be one of: " + ", ".join(VALID_SOURCE_KINDS) + ".")
    if errors:
        raise ValidationError(errors)
    label = str(source_label or "").strip()[:MAX_LABEL_CHARS] or None
    with transaction(url, user_id) as connection:
        connection.execute(insert(chat).values(user_id=user_id, role="user", content=question))
        connection.execute(
            insert(chat).values(
                user_id=user_id,
                role="assistant",
                content=answer,
                source_kind=source_kind,
                source_label=label,
            )
        )


def list_chat_messages(user_id, limit: int = 50, url: str | None = None) -> list[dict]:
    """Return this user's latest `limit` messages, oldest first."""
    user_id = validate_record_id(user_id)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIST_LIMIT:
        raise ValidationError([f"Limit must be a whole number between 1 and {MAX_LIST_LIMIT}."])
    query = select(chat).where(chat.c.user_id == user_id).order_by(chat.c.id.desc()).limit(limit)
    with transaction(url, user_id) as connection:
        return [dict(row) for row in connection.execute(query).mappings()][::-1]


def delete_chat_messages(user_id, url: str | None = None) -> int:
    user_id = validate_record_id(user_id)
    with transaction(url, user_id) as connection:
        return connection.execute(delete(chat).where(chat.c.user_id == user_id)).rowcount
