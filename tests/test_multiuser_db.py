"""Migrations, user isolation, deletion, reset, backup and import.

Runs on SQLite, and also on PostgreSQL when TEST_DATABASE_URL points at a THROWAWAY
database owned by a superuser (its tables are dropped).
"""

import os
import sqlite3
from contextlib import closing

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url

from database import attempts_db, chat_db, chat_store, db, engine, records_db, user_data, users_db
from scripts import backup_sqlite, import_sqlite
from utils.validators import ValidationError

FAKE_HASH = "$argon2id$test-only"
APP_ROLE, APP_PASSWORD = "healthai_test_app", "test-only-password"
POSTGRES_URL = os.getenv("TEST_DATABASE_URL", "").strip()


def migrate(url: str, target: str = "head") -> None:
    config = Config(str(engine.PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(engine.PROJECT_ROOT / "migrations"))
    config.attributes["url"] = url
    (command.downgrade if target == "base" else command.upgrade)(config, target)


def run_sql(url: str, *statements: str) -> None:
    with engine.transaction(url) as connection:
        for statement in statements:
            connection.execute(text(statement))


@pytest.fixture(params=["sqlite", "postgres"])
def urls(request, tmp_path):
    """Yield (owner_url, app_url). On SQLite they are the same file."""
    if request.param == "sqlite":
        url = "sqlite:///" + (tmp_path / "multi.db").as_posix()
        migrate(url)
        yield url, url
        return
    if not POSTGRES_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    migrate(POSTGRES_URL, "base")
    migrate(POSTGRES_URL)
    run_sql(
        POSTGRES_URL,
        f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN "
        f"CREATE ROLE {APP_ROLE} LOGIN PASSWORD '{APP_PASSWORD}' NOSUPERUSER NOBYPASSRLS; "
        "END IF; END $$",
        f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}",
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE}",
        f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE}",
    )
    app_url = make_url(engine.get_url(POSTGRES_URL)).set(username=APP_ROLE, password=APP_PASSWORD)
    yield POSTGRES_URL, app_url.render_as_string(hide_password=False)


@pytest.fixture()
def two_users(urls):
    """User A has one record and one chat exchange. User B starts empty."""
    url = urls[1]
    a = users_db.create_user("user_a", FAKE_HASH, url)
    b = users_db.create_user("user_b", FAKE_HASH, url)
    record = records_db.create_record(a, "A's record (fictional)", "Vitals", "2026-12-01", url=url)
    chat_store.add_chat_exchange(a, "A's question", "A's answer", "fallback", url=url)
    return url, a, b, record


def snapshot(url, user_id):
    return user_data.export_user_data(user_id, url)


def test_user_b_cannot_read_change_or_delete_user_a_data(two_users):
    url, a, b, record = two_users
    before = snapshot(url, a)
    assert records_db.get_record(b, record, url) is None
    assert records_db.list_records(b, url=url) == []
    assert records_db.update_record(b, record, "Hijacked", "Other", "2026-12-02", url=url) is False
    assert records_db.delete_record(b, record, url) is False
    assert chat_store.list_chat_messages(b, url=url) == []
    assert chat_store.delete_chat_messages(b, url) == 0
    assert snapshot(url, b) == {"health_records": [], "chat_messages": []}
    assert snapshot(url, a) == before


def test_owner_can_update_and_delete(two_users):
    url, a, _, record = two_users
    assert records_db.update_record(a, record, "Changed", "Other", "2026-12-02", url=url)
    assert records_db.get_record(a, record, url)["title"] == "Changed"
    assert records_db.delete_record(a, record, url)
    assert chat_store.delete_chat_messages(a, url) == 2


@pytest.mark.parametrize("bad", [None, 0, -1, "1", True])
def test_a_missing_or_forged_user_id_is_rejected(urls, bad):
    with pytest.raises(ValidationError):
        records_db.list_records(bad, url=urls[1])
    with pytest.raises(ValidationError):
        chat_store.list_chat_messages(bad, url=urls[1])


def test_duplicate_usernames_and_plain_passwords_are_rejected(urls):
    url = urls[1]
    users_db.create_user("asha", FAKE_HASH, url)
    with pytest.raises(ValidationError):
        users_db.create_user("  ASHA ", FAKE_HASH, url)
    with pytest.raises(ValidationError):
        users_db.create_user("other", "plain-password", url)


def test_deleting_one_account_keeps_the_other(two_users):
    url, a, b, _ = two_users
    records_db.create_record(b, "B's record (fictional)", "Exercise", "2026-12-03", url=url)
    assert users_db.delete_user(a, url)
    assert snapshot(url, a) == {"health_records": [], "chat_messages": []}
    assert len(snapshot(url, b)["health_records"]) == 1


def test_demo_reset_only_affects_its_own_user(two_users):
    url, a, b, _ = two_users
    before = snapshot(url, a)
    added = user_data.reset_demo_data(b, url)
    assert added > 0 and user_data.reset_demo_data(b, url) == added  # no build-up
    assert len(records_db.list_records(b, url=url)) == added
    assert snapshot(url, a) == before


def test_errors_do_not_reveal_details(urls):
    with pytest.raises(db.DatabaseError) as error:
        run_sql(urls[1], "SELECT * FROM secret_table_name")
    assert str(error.value) == engine.SAFE_MESSAGE


def test_migrations_keep_data_when_run_again(two_users, urls):
    url, a, _, _ = two_users
    before = snapshot(url, a)
    migrate(urls[0])
    assert snapshot(url, a) == before


def test_migrations_create_and_remove_tables(urls):
    owner = urls[0]
    tables = {"users", "health_records", "chat_messages", "import_log", "login_attempts"}
    assert tables <= set(inspect(engine.get_engine(owner)).get_table_names())
    migrate(owner, "base")
    assert not tables & set(inspect(engine.get_engine(owner)).get_table_names())


def test_row_level_security_blocks_unfiltered_queries(two_users, urls):
    url, a, b, _ = two_users
    if urls[0] == url:
        pytest.skip("row-level security exists only in PostgreSQL")
    for user_id, expected in ((None, 0), (b, 0), (a, 1)):
        with engine.transaction(url, user_id) as connection:
            count = connection.execute(text("SELECT COUNT(*) FROM health_records")).scalar_one()
        assert count == expected
    with engine.transaction(url, b) as connection:
        assert connection.execute(text("DELETE FROM chat_messages")).rowcount == 0
    with pytest.raises(db.DatabaseError):  # B cannot insert a row owned by A
        with engine.transaction(url, b) as connection:
            connection.execute(
                text(
                    "INSERT INTO chat_messages (user_id, role, content, created_at) "
                    "VALUES (:a, 'user', 'x', 'x')"
                ),
                {"a": a},
            )


@pytest.fixture()
def old_database(tmp_path):
    """A database in the ORIGINAL single-user format, with fictional data."""
    path = tmp_path / "old folder" / "healthai.db"  # the space checks path handling
    db.init_database(path)
    db.create_record("Old record (fictional)", "Vitals", "2026-11-01", db_path=path)
    chat_db.add_chat_exchange("Old question", "Old answer", "fallback", db_path=path)
    return path


def test_backup_is_complete_and_leaves_the_source_alone(old_database, tmp_path):
    before = old_database.read_bytes()
    first = backup_sqlite.backup(old_database, tmp_path / "backups")
    second = backup_sqlite.backup(old_database, tmp_path / "backups")
    assert first != second and old_database.read_bytes() == before
    with closing(sqlite3.connect(first)) as copy:
        assert copy.execute("SELECT COUNT(*) FROM chat_messages").fetchone()[0] == 2


def test_import(old_database, two_users, urls, tmp_path):
    url, a, b, _ = two_users
    before_source, before_a = old_database.read_bytes(), snapshot(url, a)

    def run(**options):
        return import_sqlite.run_import(
            old_database, "user_b", url=url, backup_folder=tmp_path / "backups", **options
        )

    expected = {"health_records": 1, "chat_messages": 2}
    assert run() == expected and snapshot(url, b)["health_records"] == []  # dry run
    if url != urls[0]:  # online database: needs the fictional-data confirmation
        with pytest.raises(import_sqlite.ImportRefused):
            run(apply=True)
    assert run(apply=True, confirm_fictional=True) == expected
    assert snapshot(url, b)["health_records"][0]["title"] == "Old record (fictional)"
    with pytest.raises(import_sqlite.ImportRefused):
        run(apply=True, confirm_fictional=True)
    assert len(snapshot(url, b)["chat_messages"]) == 2
    assert snapshot(url, a) == before_a
    assert old_database.read_bytes() == before_source


def test_failed_import_saves_nothing(old_database, two_users, tmp_path, monkeypatch):
    url, _, b, _ = two_users
    data = import_sqlite.read_source(old_database)
    data["chat_messages"][-1]["role"] = "intruder"  # rejected after the records are inserted
    monkeypatch.setattr(import_sqlite, "read_source", lambda _source: data)
    with pytest.raises(db.DatabaseError):
        import_sqlite.run_import(
            old_database, "user_b", True, True, url, backup_folder=tmp_path / "backups"
        )
    assert snapshot(url, b) == {"health_records": [], "chat_messages": []}


def test_rate_limit_storage(urls):
    url = urls[1]  # the restricted application role on PostgreSQL
    first = attempts_db.reserve("key", 2, 60, 1000.0, url)
    assert first and attempts_db.reserve("key", 2, 60, 1001.0, url)
    assert attempts_db.reserve("key", 2, 60, 1002.0, url) is None
    assert attempts_db.reserve("other", 2, 60, 1002.0, url)
    attempts_db.release(first, url)
    assert attempts_db.reserve("key", 2, 60, 1003.0, url)
    assert attempts_db.reserve("key", 2, 60, 2000.0, url)  # old attempts expire
