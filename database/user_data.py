"""Whole-account data actions: export and demo reset. Only ever touches one user's rows."""

import csv
from pathlib import Path

from sqlalchemy import delete, insert, select

from database.engine import transaction
from database.models import chat_messages, health_records
from utils.validators import validate_record_id, validate_record_input

SAMPLE_PATH = Path(__file__).resolve().parent.parent / "data" / "sample_data.csv"


def export_user_data(user_id, url: str | None = None) -> dict:
    """Return all of one user's records and chat messages."""
    user_id = validate_record_id(user_id)
    result = {}
    with transaction(url, user_id) as connection:
        for table in (health_records, chat_messages):
            query = select(table).where(table.c.user_id == user_id).order_by(table.c.id)
            result[table.name] = [
                {key: value for key, value in row.items() if key != "user_id"}
                for row in connection.execute(query).mappings()
            ]
    return result


def _clean_sample(row: dict) -> dict:
    # Some sample rows name a measurement without a value (to demonstrate missing data).
    # A saved record cannot do that, so those rows are stored without a measurement.
    has_value = bool((row["measurement_value"] or "").strip())
    return validate_record_input(
        row["title"],
        row["category"],
        row["record_date"],
        None,
        row["measurement_name"] if has_value else None,
        row["measurement_value"],
        row["measurement_unit"] if has_value else None,
    )


def _sample_rows(user_id: int) -> list[dict]:
    with SAMPLE_PATH.open(encoding="utf-8", newline="") as handle:
        return [{"user_id": user_id, **_clean_sample(row)} for row in csv.DictReader(handle)]


def reset_demo_data(user_id, url: str | None = None) -> int:
    """Replace THIS user's records and chat with the fictional samples. Returns records added."""
    user_id = validate_record_id(user_id)
    rows = _sample_rows(user_id)  # read and validate before deleting anything
    with transaction(url, user_id) as connection:
        for table in (health_records, chat_messages):
            connection.execute(delete(table).where(table.c.user_id == user_id))
        connection.execute(insert(health_records), rows)
    return len(rows)


def delete_user_data(user_id, url: str | None = None) -> dict[str, int]:
    """Delete this user's records and chat, keeping the account."""
    user_id = validate_record_id(user_id)
    with transaction(url, user_id) as connection:
        return {
            table.name: connection.execute(delete(table).where(table.c.user_id == user_id)).rowcount
            for table in (health_records, chat_messages)
        }
