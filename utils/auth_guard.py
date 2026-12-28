"""Session handling for pages. The only source of the current user_id."""

import os
import secrets
import time

import streamlit as st

from database import users_db
from database.db import DatabaseError
from database.migrate import upgrade_local

IDLE_SECONDS = 30 * 60
ABSOLUTE_SECONDS = 8 * 60 * 60


def prepare() -> None:
    """Load deployment secrets into the environment and make sure the local database exists."""
    try:
        for name, value in st.secrets.items():
            if isinstance(value, (str, int, float)):
                os.environ.setdefault(name, str(value))
    except FileNotFoundError:
        pass  # no secrets file: local use with .env
    try:
        upgrade_local()
    except DatabaseError as error:
        st.error(str(error))
        st.stop()


def session_key() -> str:
    return st.session_state.setdefault("session_key", secrets.token_hex(16))


def client_ip() -> str | None:
    """Only used once TRUST_CLIENT_IP has been verified for the hosting platform."""
    if os.getenv("TRUST_CLIENT_IP", "").strip().lower() != "true":
        return None
    return st.context.ip_address


def start_session(user: dict) -> None:
    st.session_state.clear()  # nothing from an earlier visitor or anonymous session survives
    now = time.time()
    st.session_state["auth"] = {
        "user_id": user["id"],
        "username": user["username"],
        "login_at": now,
        "last_seen": now,
    }


def end_session() -> None:
    st.session_state.clear()


def current_user() -> dict | None:
    """Return the logged-in user, or None. Expired or deleted accounts are logged out."""
    auth = st.session_state.get("auth")
    if not auth:
        return None
    now = time.time()
    if now - auth["last_seen"] > IDLE_SECONDS or now - auth["login_at"] > ABSOLUTE_SECONDS:
        end_session()
        return None
    try:
        account = users_db.get_user_by_id(auth["user_id"])
    except DatabaseError as error:
        st.error(str(error))
        st.stop()
    if account is None or account["username"] != auth["username"]:
        end_session()
        return None
    auth["last_seen"] = now
    return auth


def require_user() -> int:
    """Call at the top of every protected page. Stops the page unless someone is logged in."""
    prepare()
    user = current_user()
    if user is None:
        st.warning("Please log in to use this page.")
        st.stop()
    return user["user_id"]
