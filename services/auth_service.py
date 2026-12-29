"""Registration, login and password checks. No Streamlit here.

Limits are never keyed on the username alone, so nobody can lock another person out
by typing their name with wrong passwords.
"""

import hmac
import os
import threading
import time

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from database import attempts_db, users_db
from utils.config import is_cloud
from utils.validators import ValidationError

MIN_PASSWORD, MAX_PASSWORD = 15, 128
MIN_CLOUD_INVITE = 20  # attempt limits are per browser session, so the code itself must be strong
WINDOW_SECONDS = 15 * 60
SESSION_LIMIT = 5  # failed attempts from one browser session
IP_USER_LIMIT = 5  # failed attempts from one address against one username
IP_LIMIT = 20  # failed attempts from one address in total
LOGIN_FAILED = "Incorrect username or password."
TOO_MANY = "Too many attempts. Please wait 15 minutes and try again."
COMMON_PASSWORDS = {
    "123456789012345", "passwordpassword", "password12345678", "qwertyuiopasdfgh",
    "qwerty123456789", "iloveyouiloveyou", "adminadminadmin", "welcomewelcome1",
    "letmeinletmeinletmein", "healthaihealthai",
}

_HASHER = PasswordHasher()  # Argon2id with the library's recommended settings
_DUMMY_HASH = _HASHER.hash("not-a-real-password")
_HASH_SLOTS = threading.BoundedSemaphore(2)  # each hash uses a lot of memory


class AuthError(Exception):
    """The message is safe to show to the user."""


def _verify(password_hash: str, password: str) -> bool:
    with _HASH_SLOTS:
        try:
            return _HASHER.verify(password_hash, password)
        except (VerificationError, InvalidHashError):
            return False


def _reserve(keys: list[tuple[str, int]]) -> list[int]:
    reserved = []
    for key, limit in keys:
        attempt_id = attempts_db.reserve(key, limit, WINDOW_SECONDS, time.time())
        if attempt_id is None:
            _release(reserved)
            raise AuthError(TOO_MANY)
        reserved.append(attempt_id)
    return reserved


def _release(attempt_ids: list[int]) -> None:
    for attempt_id in attempt_ids:
        attempts_db.release(attempt_id)


def _keys(kind: str, session_key: str, ip: str | None, username: str = "") -> list[tuple[str, int]]:
    keys = [(f"{kind}:session:{session_key}", SESSION_LIMIT)]
    if ip:
        keys.append((f"{kind}:ip:{ip}", IP_LIMIT))
        if username:
            keys.append((f"{kind}:ip-user:{ip}:{username}", IP_USER_LIMIT))
    return keys


def validate_password(password: str, username: str) -> None:
    errors = []
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        errors.append(f"Password must be {MIN_PASSWORD} to {MAX_PASSWORD} characters. A phrase works well.")
    if password.lower() in COMMON_PASSWORDS or len(set(password)) < 5:
        errors.append("That password is too easy to guess.")
    if username and username in password.lower():
        errors.append("Password must not contain your username.")
    if errors:
        raise ValidationError(errors)


def register(username, password, confirmation, invite_code, agreed, session_key, ip=None) -> dict:
    expected = os.getenv("INVITE_CODE", "").strip()
    if not expected or (is_cloud() and len(expected) < MIN_CLOUD_INVITE):
        raise AuthError("Registration is closed.")
    reserved = _reserve(_keys("invite", session_key, ip))
    if not hmac.compare_digest(str(invite_code).strip().encode(), expected.encode()):
        raise AuthError("That invite code is not valid.")
    _release(reserved)
    if agreed is not True:
        raise ValidationError(["Please confirm the statement about age and fictional data."])
    name = users_db.normalise_username(username)
    validate_password(password, name)
    if password != confirmation:
        raise ValidationError(["The two passwords do not match."])
    with _HASH_SLOTS:
        password_hash = _HASHER.hash(password)
    user_id = users_db.create_user(name, password_hash)
    return {"id": user_id, "username": name}


def authenticate(username, password, session_key, ip=None) -> dict:
    try:
        name = users_db.normalise_username(username)
    except ValidationError:
        name = ""
    if len(password) > MAX_PASSWORD:
        raise AuthError(LOGIN_FAILED)
    reserved = _reserve(_keys("login", session_key, ip, name))
    user = users_db.get_user_by_username(name) if name else None
    # Verify against a dummy hash for unknown names, so both cases take similar time.
    valid = _verify(user["password_hash"] if user else _DUMMY_HASH, password)
    if not (user and valid):
        raise AuthError(LOGIN_FAILED)
    _release(reserved)
    return {"id": user["id"], "username": user["username"]}
