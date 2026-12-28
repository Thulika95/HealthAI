"""User accounts. Password hashing and login rules arrive in Stage 3."""

import re

from sqlalchemy import delete, insert, select

from database.engine import transaction
from database.models import users
from utils.validators import ValidationError, validate_record_id

USERNAME_PATTERN = re.compile(r"[a-z0-9_]{3,32}")


def normalise_username(username) -> str:
    """Trim and lower-case, so 'Asha' and 'asha' are the same account."""
    name = str(username or "").strip().lower()
    if not USERNAME_PATTERN.fullmatch(name):
        raise ValidationError(["Username must be 3-32 letters, digits or underscores."])
    return name


def get_user_by_username(username, url: str | None = None) -> dict | None:
    query = select(users).where(users.c.username == normalise_username(username))
    with transaction(url) as connection:
        row = connection.execute(query).mappings().first()
        return dict(row) if row else None


def create_user(username, password_hash: str, url: str | None = None) -> int:
    """Store an account. The caller must pass a password HASH, never a password."""
    name = normalise_username(username)
    if not str(password_hash).startswith("$argon2"):
        raise ValidationError(["A password hash is required."])
    if get_user_by_username(name, url):
        raise ValidationError(["That username is not available."])
    with transaction(url) as connection:
        result = connection.execute(insert(users).values(username=name, password_hash=password_hash))
        return result.inserted_primary_key[0]


def delete_user(user_id, url: str | None = None) -> bool:
    """Delete one account. The database removes that user's rows with it (ON DELETE CASCADE)."""
    user_id = validate_record_id(user_id)
    with transaction(url, user_id) as connection:
        return connection.execute(delete(users).where(users.c.id == user_id)).rowcount > 0


def get_user_by_id(user_id, url: str | None = None) -> dict | None:
    user_id = validate_record_id(user_id)
    with transaction(url) as connection:
        row = connection.execute(select(users).where(users.c.id == user_id)).mappings().first()
        return dict(row) if row else None
