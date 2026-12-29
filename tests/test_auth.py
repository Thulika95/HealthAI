"""Registration, login, rate limits, sessions and protected pages. Fictional accounts only."""

import time

import pytest
from conftest import sign_in
from streamlit.testing.v1 import AppTest

from database import engine, records_db, users_db
from services import auth_service as auth
from utils.validators import ValidationError

PASSWORD = "correct horse battery staple"
INVITE = "test-invite-code"
PROTECTED = [
    "views/dashboard.py",
    "pages/1_Health_Assistant.py",
    "pages/2_Health_Records.py",
    "pages/3_Health_Analytics.py",
    "pages/4_Medical_Reports.py",
    "pages/5_Health_Guides.py",
    "pages/6_Privacy_and_Data.py",
]


@pytest.fixture(autouse=True)
def invite(monkeypatch, app_db):
    monkeypatch.setenv("INVITE_CODE", INVITE)


def register(name="asha", password=PASSWORD, code=INVITE, agreed=True, session="s1", confirm=None):
    return auth.register(name, password, confirm or password, code, agreed, session)


def script(path: str) -> AppTest:
    return AppTest.from_file(str(engine.PROJECT_ROOT / path), default_timeout=30)


def test_register_stores_only_an_argon2id_hash():
    register()
    stored = users_db.get_user_by_username("asha")["password_hash"]
    assert stored.startswith("$argon2id$") and PASSWORD not in stored
    assert auth.authenticate(" ASHA ", PASSWORD, "s2")["username"] == "asha"


@pytest.mark.parametrize(
    "options",
    [
        {"password": "too short"},
        {"password": "a" * 20},
        {"password": "a phrase with asha inside"},
        {"password": "x1y2z" * 30},
        {"confirm": "something different here"},
        {"agreed": False},
    ],
)
def test_invalid_registration_is_rejected(options):
    with pytest.raises(ValidationError):
        register(**options)
    assert users_db.get_user_by_username("asha") is None


def test_duplicate_account_is_rejected():
    register()
    with pytest.raises(ValidationError):
        register("Asha", session="s2")


def test_wrong_or_missing_invite_code(monkeypatch):
    with pytest.raises(auth.AuthError):
        register(code="guess")
    monkeypatch.setenv("INVITE_CODE", "")
    with pytest.raises(auth.AuthError, match="closed"):
        register(code="")


def test_wrong_password_and_unknown_user_look_the_same():
    register()
    for name, password in (("asha", "wrong password here"), ("nobody", PASSWORD), ("!!", PASSWORD)):
        with pytest.raises(auth.AuthError) as error:
            auth.authenticate(name, password, "s2")
        assert str(error.value) == auth.LOGIN_FAILED


def fail(times: int, session: str, ip: str | None = None):
    for number in range(times):
        with pytest.raises(auth.AuthError):
            auth.authenticate("asha", "wrong password here", f"{session}-{number}" if ip else session, ip)


def test_attacker_cannot_lock_the_owner_out():
    register()
    fail(auth.SESSION_LIMIT, "attacker")
    with pytest.raises(auth.AuthError, match="Too many"):
        auth.authenticate("asha", PASSWORD, "attacker")
    assert auth.authenticate("asha", PASSWORD, "owner")


def test_address_limit_applies_across_sessions_but_not_to_other_addresses():
    register()
    fail(auth.IP_USER_LIMIT, "bot", ip="203.0.113.5")
    with pytest.raises(auth.AuthError, match="Too many"):
        auth.authenticate("asha", PASSWORD, "new-session", "203.0.113.5")
    assert auth.authenticate("asha", PASSWORD, "owner", "198.51.100.7")


def test_limit_expires(monkeypatch):
    register()
    fail(auth.SESSION_LIMIT, "s9")
    later = time.time() + auth.WINDOW_SECONDS + 1
    monkeypatch.setattr(auth.time, "time", lambda: later)
    assert auth.authenticate("asha", PASSWORD, "s9")


@pytest.mark.parametrize("path", PROTECTED)
def test_pages_are_closed_to_visitors(path):
    app = script(path)
    app.run()
    assert not app.exception, [error.value for error in app.exception]
    assert any("Please log in" in warning.value for warning in app.warning)
    assert not app.metric and not app.dataframe and not app.chat_input and not app.button


def test_login_then_logout_clears_the_session():
    register()
    app = script("app.py")
    app.run()
    app.text_input(key="login_username").set_value("asha")
    app.text_input(key="login_password").set_value(PASSWORD)
    app.button[0].click().run()
    assert not app.exception, [error.value for error in app.exception]
    assert app.session_state["auth"]["username"] == "asha"
    app.session_state["result_symptom"] = "private"
    app.button(key="logout").click().run()
    assert "auth" not in app.session_state and "result_symptom" not in app.session_state


def test_registration_page_creates_an_account():
    app = script("views/register.py")
    app.run()
    for key, value in (("invite", INVITE), ("username", "asha"), ("password", PASSWORD), ("confirmation", PASSWORD)):
        app.text_input(key=f"register_{key}").set_value(value)
    app.checkbox(key="register_agreed").check()
    app.button[0].click().run()
    assert users_db.get_user_by_username("asha") is not None


@pytest.mark.parametrize("age", [31 * 60, 9 * 60 * 60])
def test_old_sessions_expire(user, age):
    app = sign_in(script("views/dashboard.py"), user, time.time() - age)
    app.run()
    assert any("Please log in" in warning.value for warning in app.warning)


def test_session_of_a_deleted_account_ends(user):
    users_db.delete_user(user["id"])
    app = sign_in(script("views/dashboard.py"), user)
    app.run()
    assert any("Please log in" in warning.value for warning in app.warning)


def test_pages_show_only_the_signed_in_users_data(signed_in, user):
    other = users_db.create_user("other", "$argon2id$test-only")
    records_db.create_record(other, "Someone else (fictional)", "Vitals", "2026-12-01")
    assert signed_in("app.py").metric[0].value == "0"
    for path in ("pages/2_Health_Records.py", "pages/6_Privacy_and_Data.py"):
        app = signed_in(path)
        assert not app.exception and not app.dataframe
    assert app.metric[0].value == "0"


def test_delete_account_needs_the_password(signed_in):
    account = register("leaver")
    app = sign_in(script("pages/6_Privacy_and_Data.py"), account)
    app.run()
    app.text_input(key="delete_account_password").set_value("wrong password here").run()
    app.button(key="delete_account").click().run()
    assert users_db.get_user_by_username("leaver") is not None
    app.text_input(key="delete_account_password").set_value(PASSWORD).run()
    app.button(key="delete_account").click().run()
    assert users_db.get_user_by_username("leaver") is None


def test_cloud_mode_needs_a_long_invite_code(monkeypatch):
    monkeypatch.setenv("APP_MODE", "cloud")
    with pytest.raises(auth.AuthError, match="closed"):
        register()
    long_code = "x7Kp2mQ9vL4tR8wZ3nB6"
    monkeypatch.setenv("INVITE_CODE", long_code)
    assert register(code=long_code)["username"] == "asha"
