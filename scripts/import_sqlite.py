"""Copy the old single-user database into one account. Dry run unless --apply is given.

    python -m scripts.import_sqlite --username NAME
    python -m scripts.import_sqlite --username NAME --apply

The source is opened read-only. The import is all or nothing and cannot run twice.
"""

import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from sqlalchemy import func, insert, select

from database.db import DatabaseError
from database.engine import get_engine, transaction
from database.models import chat_messages, health_records, import_log
from database.users_db import get_user_by_username
from scripts.backup_sqlite import DEFAULT_FOLDER, backup, open_read_only, sha256
from utils.validators import ValidationError

TABLES = (health_records, chat_messages)


class ImportRefused(Exception):
    pass


def read_source(source: Path) -> dict[str, list[dict]]:
    with closing(open_read_only(source)) as connection:
        connection.row_factory = sqlite3.Row
        return {
            table.name: [
                dict(row) for row in connection.execute(f"SELECT * FROM {table.name} ORDER BY id")
            ]
            for table in TABLES
        }


def run_import(
    source: Path,
    username: str,
    apply: bool = False,
    confirm_fictional: bool = False,
    url: str | None = None,
    backup_folder: Path = DEFAULT_FOLDER,
) -> dict[str, int]:
    """Return how many rows per table were (or, in a dry run, would be) imported."""
    source = Path(source)
    if not source.is_file():
        raise ImportRefused(f"No database found at {source}")
    user = get_user_by_username(username, url)
    if user is None:
        raise ImportRefused(f"No account called '{username}'. Create the account first.")
    remote = get_engine(url).dialect.name != "sqlite"
    if apply and remote and not confirm_fictional:
        raise ImportRefused("Add --confirm-fictional: only fictional data may be sent online.")

    fingerprint = sha256(source)
    data = read_source(source)
    counts = {name: len(rows) for name, rows in data.items()}

    with transaction(url, user["id"]) as connection:
        already = connection.execute(
            select(func.count())
            .select_from(import_log)
            .where(import_log.c.user_id == user["id"], import_log.c.source_sha256 == fingerprint)
        ).scalar_one()
        if already:
            raise ImportRefused("This file has already been imported into that account.")
        if not apply:
            return counts
        backup(source, backup_folder)
        for table in TABLES:
            count = select(func.count()).select_from(table).where(table.c.user_id == user["id"])
            before = connection.execute(count).scalar_one()
            rows = [
                {**{k: v for k, v in row.items() if k != "id"}, "user_id": user["id"]}
                for row in data[table.name]
            ]
            if rows:
                connection.execute(insert(table), rows)
            if connection.execute(count).scalar_one() - before != len(rows):
                raise ImportRefused(f"Row count check failed for {table.name}; nothing was saved.")
        connection.execute(insert(import_log).values(user_id=user["id"], source_sha256=fingerprint))
        if sha256(source) != fingerprint:
            raise ImportRefused("The source changed during the import. Stop the app and retry.")
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Import the old database into one account.")
    parser.add_argument("--source", type=Path, default=Path("data/healthai.db"))
    parser.add_argument("--username", required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm-fictional", action="store_true")
    args = parser.parse_args()
    try:
        counts = run_import(args.source, args.username, args.apply, args.confirm_fictional)
    except (ImportRefused, ValidationError, DatabaseError, OSError, sqlite3.Error) as error:
        print(f"Import stopped: {error}", file=sys.stderr)
        return 1
    print(("Imported: " if args.apply else "Dry run, nothing written. Would import: ") + str(counts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
