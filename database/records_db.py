"""Health records that belong to a user. Every query filters on user_id.

user_id must come from the logged-in session, never from a form or the page address.
"""

from sqlalchemy import delete, insert, select, update

from database.engine import transaction
from database.models import health_records as records
from database.models import utc_now
from utils.validators import validate_date_filter, validate_record_id, validate_record_input


def _owned(user_id: int, record_id: int):
    return (records.c.id == record_id) & (records.c.user_id == user_id)


def create_record(
    user_id,
    title,
    category,
    record_date,
    notes=None,
    measurement_name=None,
    measurement_value=None,
    measurement_unit=None,
    url: str | None = None,
) -> int:
    user_id = validate_record_id(user_id)
    clean = validate_record_input(
        title, category, record_date, notes, measurement_name, measurement_value, measurement_unit
    )
    with transaction(url, user_id) as connection:
        result = connection.execute(insert(records).values(user_id=user_id, **clean))
        return result.inserted_primary_key[0]


def get_record(user_id, record_id, url: str | None = None) -> dict | None:
    """Return the record, or None if it does not exist OR belongs to someone else."""
    user_id, record_id = validate_record_id(user_id), validate_record_id(record_id)
    with transaction(url, user_id) as connection:
        row = connection.execute(select(records).where(_owned(user_id, record_id))).mappings().first()
        return dict(row) if row else None


def list_records(
    user_id, category=None, start_date=None, end_date=None, url: str | None = None
) -> list[dict]:
    user_id = validate_record_id(user_id)
    query = select(records).where(records.c.user_id == user_id)
    if category:
        query = query.where(records.c.category == category)
    if start_date is not None:
        query = query.where(records.c.record_date >= validate_date_filter(start_date, "Start date"))
    if end_date is not None:
        query = query.where(records.c.record_date <= validate_date_filter(end_date, "End date"))
    query = query.order_by(records.c.record_date.desc(), records.c.id.desc())
    with transaction(url, user_id) as connection:
        return [dict(row) for row in connection.execute(query).mappings()]


def update_record(
    user_id,
    record_id,
    title,
    category,
    record_date,
    notes=None,
    measurement_name=None,
    measurement_value=None,
    measurement_unit=None,
    url: str | None = None,
) -> bool:
    user_id, record_id = validate_record_id(user_id), validate_record_id(record_id)
    clean = validate_record_input(
        title, category, record_date, notes, measurement_name, measurement_value, measurement_unit
    )
    statement = update(records).where(_owned(user_id, record_id))
    with transaction(url, user_id) as connection:
        return connection.execute(statement.values(updated_at=utc_now(), **clean)).rowcount > 0


def delete_record(user_id, record_id, url: str | None = None) -> bool:
    user_id, record_id = validate_record_id(user_id), validate_record_id(record_id)
    with transaction(url, user_id) as connection:
        return connection.execute(delete(records).where(_owned(user_id, record_id))).rowcount > 0
