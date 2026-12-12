"""Input validation helpers.

No Streamlit and no SQL in this file, so it is easy to test. The database layer
calls these functions before every write, so invalid data can never be saved,
no matter which page (or test) sends it.
"""

import math
import numbers
from datetime import date, datetime

from utils.constants import (
    MAX_MEASUREMENT_NAME_LENGTH,
    MAX_MEASUREMENT_UNIT_LENGTH,
    MAX_MEASUREMENT_VALUE,
    MAX_NOTES_LENGTH,
    MAX_TITLE_LENGTH,
    MIN_RECORD_YEAR,
    RECORD_CATEGORIES,
)


class ValidationError(ValueError):
    """Raised when user input is invalid. The message is safe to show to the user."""

    def __init__(self, errors: list[str]):
        super().__init__(" ".join(errors))
        self.errors = errors


def _clean_text(value) -> str:
    """Turn None into '' and remove spaces from both ends of anything else."""
    if value is None:
        return ""
    return str(value).strip()


def _parse_date(value, label: str, errors: list[str]) -> str | None:
    """Return an ISO date string (YYYY-MM-DD), or add a message to errors and return None."""
    # datetime is a subclass of date, so it must be checked first.
    if isinstance(value, datetime):
        parsed = value.date()
    elif isinstance(value, date):
        parsed = value
    else:
        try:
            parsed = date.fromisoformat(_clean_text(value))
        except ValueError:
            errors.append(f"{label} must be a valid date in YYYY-MM-DD format.")
            return None
    if parsed.year < MIN_RECORD_YEAR:
        errors.append(f"{label} must be in the year {MIN_RECORD_YEAR} or later.")
        return None
    return parsed.isoformat()


def _parse_measurement_value(value, errors: list[str]) -> float | None:
    """Return the value as a float, None if empty, or add a message to errors."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        errors.append("Measurement value must be a number.")
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        errors.append("Measurement value must be a number.")
        return None
    # NaN and infinity are "numbers" to Python but meaningless as measurements.
    if not math.isfinite(number) or abs(number) > MAX_MEASUREMENT_VALUE:
        errors.append("Measurement value is out of range.")
        return None
    return number


def validate_date_filter(value, label: str = "Date") -> str:
    """Validate one date (date object or 'YYYY-MM-DD' text). Returns an ISO string."""
    errors: list[str] = []
    parsed = _parse_date(value, label, errors)
    if errors:
        raise ValidationError(errors)
    return parsed


def validate_record_id(record_id) -> int:
    """Check that a record id is a positive whole number. Returns it as an int."""
    is_whole_number = isinstance(record_id, numbers.Integral) and not isinstance(record_id, bool)
    if not is_whole_number or record_id < 1:
        raise ValidationError(["Record id must be a positive whole number."])
    return int(record_id)


def validate_record_input(
    title,
    category,
    record_date,
    notes=None,
    measurement_name=None,
    measurement_value=None,
    measurement_unit=None,
) -> dict:
    """Validate and clean the fields of a health record.

    Returns a dict whose keys match the database columns. Raises ValidationError
    listing ALL problems at once, so the user can fix everything in one go.
    """
    errors: list[str] = []

    clean_title = _clean_text(title)
    if not clean_title:
        errors.append("Title is required.")
    elif len(clean_title) > MAX_TITLE_LENGTH:
        errors.append(f"Title must be at most {MAX_TITLE_LENGTH} characters.")

    clean_category = _clean_text(category)
    if clean_category not in RECORD_CATEGORIES:
        errors.append("Category must be one of: " + ", ".join(RECORD_CATEGORIES) + ".")

    clean_date = _parse_date(record_date, "Date", errors)

    clean_notes = _clean_text(notes)
    if len(clean_notes) > MAX_NOTES_LENGTH:
        errors.append(f"Notes must be at most {MAX_NOTES_LENGTH} characters.")

    clean_name = _clean_text(measurement_name)
    clean_unit = _clean_text(measurement_unit)
    if len(clean_name) > MAX_MEASUREMENT_NAME_LENGTH:
        errors.append(f"Measurement name must be at most {MAX_MEASUREMENT_NAME_LENGTH} characters.")
    if len(clean_unit) > MAX_MEASUREMENT_UNIT_LENGTH:
        errors.append(f"Measurement unit must be at most {MAX_MEASUREMENT_UNIT_LENGTH} characters.")

    errors_before_value = len(errors)
    clean_value = _parse_measurement_value(measurement_value, errors)
    value_was_invalid = len(errors) > errors_before_value
    if clean_value is not None and not clean_name:
        errors.append("Measurement name is required when a measurement value is entered.")
    if clean_value is None and not value_was_invalid and (clean_name or clean_unit):
        errors.append("Enter a measurement value, or clear the measurement name and unit.")

    if errors:
        raise ValidationError(errors)

    return {
        "title": clean_title,
        "category": clean_category,
        "record_date": clean_date,
        "notes": clean_notes or None,
        "measurement_name": clean_name or None,
        "measurement_value": clean_value,
        "measurement_unit": clean_unit or None,
    }