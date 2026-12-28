"""Keep the LOCAL SQLite database up to date. PostgreSQL is migrated by hand with Alembic."""

from functools import lru_cache

from alembic import command
from alembic.config import Config

from database import engine
from database.db import DatabaseError


@lru_cache(maxsize=32)
def _upgrade(url: str) -> None:
    config = Config()
    config.set_main_option("script_location", str(engine.PROJECT_ROOT / "migrations"))
    config.attributes["url"] = url
    command.upgrade(config, "head")


def upgrade_local() -> None:
    url = engine.get_url()
    if not url.startswith("sqlite"):
        return
    try:
        engine.get_engine(url)  # creates the folder
        _upgrade(url)
    except Exception as error:
        raise DatabaseError(engine.SAFE_MESSAGE) from error
