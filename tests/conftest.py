"""Shared fixtures for page and login tests. Temporary databases only."""

import time

import pytest
from streamlit.testing.v1 import AppTest

from database import engine, users_db
from database.migrate import upgrade_local

FAKE_HASH = "$argon2id$test-only"


@pytest.fixture()
def app_db(monkeypatch, tmp_path) -> str:
    """Point the app at a new, migrated, throwaway database."""
    url = "sqlite:///" + (tmp_path / "app.db").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.delenv("TRUST_CLIENT_IP", raising=False)
    monkeypatch.setenv("AI_PROVIDER", "fallback")
    monkeypatch.setenv("APP_MODE", "local")
    upgrade_local()
    return url


@pytest.fixture()
def user(app_db) -> dict:
    return {"id": users_db.create_user("tester", FAKE_HASH), "username": "tester"}


def sign_in(app: AppTest, account: dict, login_at: float | None = None) -> AppTest:
    now = time.time() if login_at is None else login_at
    app.session_state["auth"] = {
        "user_id": account["id"],
        "username": account["username"],
        "login_at": now,
        "last_seen": now,
    }
    return app


@pytest.fixture()
def signed_in(user):
    """Return a function that runs a script as the test user."""

    def run(script: str) -> AppTest:
        app = sign_in(AppTest.from_file(str(engine.PROJECT_ROOT / script), default_timeout=30), user)
        app.run()
        return app

    return run
