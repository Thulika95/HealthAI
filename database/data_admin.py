"""Privacy helpers: summarise what is stored and delete all saved data.

SQL lives in the database package, next to db.py. Deleting removes every row,
restarts the id counters, and then compacts the file (VACUUM) so deleted text
is not left behind inside the database file. This cannot erase copies made
elsewhere (backups, cloud sync, disk remnants).
"""

from pathlib import Path

from database.db import DatabaseError, get_connection, get_database_path


def _resolve(db_path) -> Path:
    return Path(db_path) if db_path is not None else get_database_path()


def get_data_summary(db_path: str | Path | None = None) -> dict:
    """Return how much is stored and where the database file is."""
    path = _resolve(db_path)
    with get_connection(path) as connection:
        records = connection.execute("SELECT COUNT(*) FROM health_records").fetchone()[0]
        messages = connection.execute("SELECT COUNT(*) FROM chat_messages").fetchone()[0]
    size = path.stat().st_size if path.exists() else 0
    return {
        "health_records": records,
        "chat_messages": messages,
        "database_path": str(path),
        "database_size_bytes": size,
    }


def delete_all_data(db_path: str | Path | None = None) -> dict:
    """Delete every health record and chat message, then compact the file.

    Returns how many rows were deleted and whether compaction worked.
    """
    path = _resolve(db_path)
    with get_connection(path) as connection:
        records = connection.execute("DELETE FROM health_records").rowcount
        messages = connection.execute("DELETE FROM chat_messages").rowcount
        # Restart the id counters so a fresh start really is fresh.
        connection.execute(
            "DELETE FROM sqlite_sequence WHERE name IN ('health_records', 'chat_messages')"
        )

    # VACUUM cannot run inside a transaction, so it gets its own connection.
    try:
        with get_connection(path) as connection:
            connection.execute("VACUUM")
        compacted = True
    except DatabaseError:
        compacted = False
    return {"health_records": records, "chat_messages": messages, "compacted": compacted}