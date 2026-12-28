"""Storage for rate limiting (login, invite code and AI calls). No usernames or IP addresses are stored, only hashes of keys."""

import hashlib

from sqlalchemy import delete, func, insert, select

from database.engine import transaction
from database.models import login_attempts as attempts


MAX_WINDOW_SECONDS = 24 * 60 * 60


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def reserve(key: str, limit: int, window_seconds: int, now: float, url: str | None = None) -> int | None:
    """Count this attempt. Returns its id, or None if the key already used up its limit."""
    key_hash = _hash(key)
    with transaction(url) as connection:
        # Expire this key's old rows. Other keys may use longer windows, so only
        # rows older than the longest window (one day) are removed for everyone.
        connection.execute(
            delete(attempts).where(
                ((attempts.c.key_hash == key_hash) & (attempts.c.attempted_at < now - window_seconds))
                | (attempts.c.attempted_at < now - MAX_WINDOW_SECONDS)
            )
        )
        new_id = connection.execute(
            insert(attempts).values(key_hash=key_hash, attempted_at=now)
        ).inserted_primary_key[0]
        used = connection.execute(
            select(func.count()).select_from(attempts).where(attempts.c.key_hash == key_hash)
        ).scalar_one()
        if used > limit:  # a refused attempt does not extend the block
            connection.execute(delete(attempts).where(attempts.c.id == new_id))
            return None
        return new_id


def release(attempt_id: int, url: str | None = None) -> None:
    """Forget one attempt, because it succeeded."""
    with transaction(url) as connection:
        connection.execute(delete(attempts).where(attempts.c.id == attempt_id))
