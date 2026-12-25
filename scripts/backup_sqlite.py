"""Make a verified copy of a SQLite database without changing the original.

    python -m scripts.backup_sqlite --source data/healthai.db
"""

import argparse
import hashlib
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

DEFAULT_FOLDER = Path.home() / "HealthAI_backups"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def open_read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)


def backup(source: Path, folder: Path = DEFAULT_FOLDER) -> Path:
    """Copy source into a new time-stamped file and check it. Never overwrites a file."""
    source, folder = Path(source), Path(folder)
    if not source.is_file():
        raise FileNotFoundError(f"No database found at {source}")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{source.stem}-{datetime.now():%Y%m%d-%H%M%S-%f}.db"
    target.touch(exist_ok=False)
    with closing(open_read_only(source)) as original, closing(sqlite3.connect(target)) as copy:
        original.backup(copy)
        if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError(f"The backup at {target} failed its integrity check.")
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description="Back up a SQLite database.")
    parser.add_argument("--source", type=Path, default=Path("data/healthai.db"))
    parser.add_argument("--folder", type=Path, default=DEFAULT_FOLDER)
    args = parser.parse_args()
    try:
        target = backup(args.source, args.folder)
    except (OSError, sqlite3.Error, RuntimeError) as error:
        print(f"Backup failed: {error}", file=sys.stderr)
        return 1
    print(f"Backup written to {target}\nSHA-256: {sha256(target)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
