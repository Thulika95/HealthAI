"""Tests for the input validators (utils/validators.py)."""

from datetime import date, datetime

import pytest

from utils.validators import (
    ValidationError,
    validate_date_filter,
    validate_record_id,
    validate_record_input,
)


def test_valid_record_is_cleaned():
    clean = validate_record_input(
        title="  Morning walk  ",
        category="Exercise",
        record_date=date(2026, 12, 1),
        notes="  felt fine  ",
        measurement_name=" Steps ",
        measurement_value="8000.5",
        measurement_unit=" count ",
    )
    assert clean == {
        "title": "Morning walk",
        "category": "Exercise",
        "record_date": "2026-12-01",
        "notes": "felt fine",
        "measurement_name": "Steps",
        "measurement_value": 8000.5,
        "measurement_unit": "count",
    }


def test_empty_optional_fields_become_none():
    clean = validate_record_input(
        title="Visit",
        category="Appointment",
        record_date="2026-12-01",
        notes="  ",
        measurement_name="",
        measurement_value="",
        measurement_unit=None,
    )
    assert clean["notes"] is None
    assert clean["measurement_name"] is None
    assert clean["measurement_value"] is None
    assert clean["measurement_unit"] is None


def test_all_problems_are_reported_together():
    with pytest.raises(ValidationError) as caught:
        validate_record_input(title="", category="Nope", record_date="bad")
    assert len(caught.value.errors) == 3


def test_date_filter_accepts_date_objects_and_text():
    assert validate_date_filter(date(2026, 1, 2)) == "2026-01-02"
    assert validate_date_filter("2026-01-02") == "2026-01-02"
    assert validate_date_filter(datetime(2026, 1, 2, 15, 30)) == "2026-01-02"


def test_date_filter_rejects_bad_dates():
    with pytest.raises(ValidationError):
        validate_date_filter("31/12/2026")


def test_record_id_validation():
    assert validate_record_id(5) == 5
    with pytest.raises(ValidationError):
        validate_record_id(0)