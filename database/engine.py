"""Connections for the multi-user database (SQLite locally, PostgreSQL when deployed)."""

import os
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Iterator

from dotenv import load_dotenv
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Connection, Engine, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from database.db import DatabaseError
from utils.validators import validate_record_id

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# A new file, so the original data/healthai.db is never touched.
DEFAULT_URL = "sqlite:///" + (PROJECT_ROOT / "data" / "healthai_v2.db").as_posix()

SAFE_MESSAGE = "The database operation failed. Please try again."


def get_url(url: str | None = None) -> str:
    """Return the given URL, DATABASE_URL, or the local default, with the psycopg 3 driver."""
    url = url or os.getenv("DATABASE_URL", "").strip() or DEFAULT_URL
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def _enable_foreign_keys(dbapi_connection, _record) -> None:
    dbapi_connection.execute("PRAGMA foreign_keys = ON")


@lru_cache(maxsize=8)
def _create(url: str) -> Engine:
    if make_url(url).get_backend_name() == "sqlite":
        # NullPool closes the file after each use, which matters on Windows.
        engine = create_engine(url, poolclass=NullPool)
        event.listen(engine, "connect", _enable_foreign_keys)
        return engine
    # prepare_threshold=None: prepared statements can break behind a transaction pooler.
    return create_engine(
        url, pool_pre_ping=True, hide_parameters=True, connect_args={"prepare_threshold": None}
    )


def get_engine(url: str | None = None) -> Engine:
    full_url = get_url(url)
    parsed = make_url(full_url)
    if parsed.get_backend_name() == "sqlite" and parsed.database:
        Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
    return _create(full_url)


@contextmanager
def transaction(url: str | None = None, user_id: int | None = None) -> Iterator[Connection]:
    """One transaction: commit on success, roll back on any error.

    Pass user_id for any user-owned table. On PostgreSQL it is what row-level security
    checks; it lasts only for this transaction. Errors shown to users carry no details.
    """
    try:
        with get_engine(url).begin() as connection:
            if user_id is not None and connection.dialect.name == "postgresql":
                connection.execute(
                    text("SELECT set_config('app.user_id', :uid, true)"),
                    {"uid": str(validate_record_id(user_id))},
                )
            yield connection
    except SQLAlchemyError as error:
        raise DatabaseError(SAFE_MESSAGE) from error
