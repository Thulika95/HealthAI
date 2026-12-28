"""Table definitions used by queries. The schema itself is created by migrations/."""

from datetime import datetime, timezone

from sqlalchemy import Column, Double, Integer, MetaData, String, Table, Text

metadata = MetaData()


def utc_now() -> str:
    """Same text format as SQLite's datetime('now'), so old and new data look alike."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


users = Table(
    "users",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("username", String(32)),
    Column("password_hash", String(255)),
    Column("created_at", String(19), default=utc_now),
)

health_records = Table(
    "health_records",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Integer),
    Column("title", Text),
    Column("category", Text),
    Column("record_date", String(10)),
    Column("notes", Text),
    Column("measurement_name", Text),
    Column("measurement_value", Double),
    Column("measurement_unit", Text),
    Column("created_at", String(19), default=utc_now),
    Column("updated_at", String(19), default=utc_now),
)

chat_messages = Table(
    "chat_messages",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Integer),
    Column("role", String(9)),
    Column("content", Text),
    Column("source_kind", String(8)),
    Column("source_label", String(200)),
    Column("created_at", String(19), default=utc_now),
)

import_log = Table(
    "import_log",
    metadata,
    Column("user_id", Integer, primary_key=True),
    Column("source_sha256", String(64), primary_key=True),
    Column("imported_at", String(19), default=utc_now),
)

login_attempts = Table(
    "login_attempts",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("key_hash", String(64)),
    Column("attempted_at", Double),
)
