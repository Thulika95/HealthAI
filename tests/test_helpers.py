"""Tests for the display helpers (utils/helpers.py)."""

from utils.helpers import DISPLAY_COLUMNS, format_measurement, records_to_dataframe


def test_format_measurement_with_name_value_and_unit():
    record = {"measurement_name": "Systolic BP", "measurement_value": 120.0, "measurement_unit": "mmHg"}
    assert format_measurement(record) == "Systolic BP: 120 mmHg"


def test_format_measurement_without_name_or_unit():
    assert format_measurement({"measurement_value": 8000.5}) == "8000.5"


def test_format_measurement_hides_float_noise():
    assert format_measurement({"measurement_value": 0.1 + 0.2}) == "0.3"


def test_format_measurement_without_value_is_empty():
    assert format_measurement({"measurement_name": "Weight", "measurement_value": None}) == ""


def test_records_to_dataframe_empty_list_keeps_columns():
    table = records_to_dataframe([])
    assert list(table.columns) == DISPLAY_COLUMNS
    assert len(table) == 0


def test_records_to_dataframe_builds_rows():
    records = [
        {
            "id": 7,
            "record_date": "2026-12-01",
            "category": "Vitals",
            "title": "Morning check (fictional)",
            "notes": None,
            "measurement_name": "Pulse",
            "measurement_value": 70.0,
            "measurement_unit": "bpm",
        }
    ]
    table = records_to_dataframe(records)
    assert len(table) == 1
    row = table.iloc[0]
    assert row["ID"] == 7
    assert row["Measurement"] == "Pulse: 70 bpm"
    assert row["Notes"] == ""