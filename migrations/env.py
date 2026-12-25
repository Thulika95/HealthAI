"""Alembic environment. Uses MIGRATION_DATABASE_URL, then DATABASE_URL, then local SQLite."""

import os

from alembic import context

from database import engine, models

url = context.config.attributes.get("url") or os.getenv("MIGRATION_DATABASE_URL", "").strip() or None

if context.is_offline_mode():
    raise RuntimeError("Offline SQL generation is not supported.")

with engine.get_engine(url).connect() as connection:
    context.configure(connection=connection, target_metadata=models.metadata)
    with context.begin_transaction():
        context.run_migrations()
