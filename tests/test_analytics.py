"""Tests for the analytics service (services/analytics_service.py). All data is fictional."""

import pandas as pd
import pytest
from plotly.graph_objects import Figure

from services import analytics_service as analytics


def make_record(record_id, record_date, category, name=None, value=None, unit=None):
    """Build a record dict shaped like the rows returned by db.list_records()."""
    return {
        "id": record_id,
        "record_date": record_date,
        "category": category,
        "title": "Entry (fictional)",
        "notes": None,
        "measurement_name": name,
        "measurement_value": value,
        "measurement_unit": unit,
    }


RECORDS = [
    make_record(1, "2026-10-01", "Vitals", "Weight", 71.0, "kg"),
    make_record(2, "2026-12-10", "Vitals", "Weight", 70.0, "kg"),
    make_record(3, "2026-12-01", "Exercise", "Steps", 8000, "count"),
    make_record(4, "2026-12-05", "Appointment"),
    make_record(5, "2026-11-01", "Vitals", "Weight", None, "kg"),
]


@pytest.fixture()
def frame() -> pd.DataFrame:
    return analytics.records_to_frame(RECORDS)


def ids(table: pd.DataFrame) -> list[int]:
    return sorted(int(value) for value in table["id"])


def test_records_to_frame_empty_has_expected_columns():
    table = analytics.records_to_frame([])
    assert list(table.columns) == analytics.ANALYTICS_COLUMNS
    assert table.empty
    assert pd.api.types.is_datetime64_any_dtype(table["record_date"])


def test_records_to_frame_converts_types(frame):
    assert pd.api.types.is_datetime64_any_dtype(frame["record_date"])
    assert pd.api.types.is_float_dtype(frame["measurement_value"])
    assert frame["measurement_value"].isna().sum() == 2  # record 4 (none) and record 5 (None)


def test_rows_with_invalid_dates_are_dropped():
    table = analytics.records_to_frame(
        [make_record(1, "not a date", "Vitals"), make_record(2, "2026-12-01", "Vitals")]
    )
    assert ids(table) == [2]


def test_filter_frame_by_date_range_is_inclusive(frame):
    result = analytics.filter_frame(frame, start_date="2026-12-01", end_date="2026-12-05")
    assert ids(result) == [3, 4]


def test_filter_frame_by_category(frame):
    result = analytics.filter_frame(frame, categories=["Vitals"])
    assert ids(result) == [1, 2, 5]


def test_filter_frame_combined(frame):
    result = analytics.filter_frame(frame, start_date="2026-11-01", categories=["Vitals"])
    assert ids(result) == [2, 5]


def test_filter_frame_none_means_no_filter_and_empty_list_means_nothing(frame):
    assert len(analytics.filter_frame(frame, categories=None)) == 5
    assert len(analytics.filter_frame(frame, categories=[])) == 0


def test_summary_stats_for_empty_frame():
    stats = analytics.summary_stats(analytics.records_to_frame([]))
    assert stats["total_records"] == 0
    assert stats["latest_date"] is None


def test_summary_stats_values(frame):
    stats = analytics.summary_stats(frame, today="2026-12-14")
    assert stats["total_records"] == 5
    assert stats["categories_used"] == 3
    assert stats["records_last_30_days"] == 3
    assert stats["records_with_measurements"] == 3
    assert str(stats["first_date"]) == "2026-10-01"
    assert str(stats["latest_date"]) == "2026-12-10"


def test_measurement_names_only_include_usable_values(frame):
    assert analytics.measurement_names(frame) == ["Steps", "Weight"]


def test_measurement_series_sorted_and_without_missing(frame):
    series = analytics.measurement_series(frame, "Weight")
    assert series["measurement_value"].tolist() == [71.0, 70.0]
    assert series["record_date"].is_monotonic_increasing


def test_describe_measurements(frame):
    details = analytics.describe_measurements(analytics.measurement_series(frame, "Weight"))
    assert details["count"] == 2
    assert details["minimum"] == 70.0
    assert details["maximum"] == 71.0
    assert details["average"] == pytest.approx(70.5)
    assert details["first_value"] == 71.0
    assert details["latest_value"] == 70.0
    assert details["units"] == ["kg"]


def test_describe_measurements_empty_returns_none(frame):
    assert analytics.describe_measurements(analytics.measurement_series(frame, "Nonexistent")) is None


def test_count_missing_measurements(frame):
    assert analytics.count_missing_measurements(frame) == 1


def test_category_counts(frame):
    counts = analytics.category_counts(frame)
    assert counts.iloc[0].tolist() == ["Vitals", 3]
    assert len(counts) == 3


def test_monthly_counts_include_empty_months(frame):
    counts = analytics.monthly_counts(frame)
    assert counts["month"].tolist() == ["2026-10", "2026-11", "2026-12"]
    assert counts["records"].tolist() == [1, 1, 3]

    gap = analytics.monthly_counts(frame[frame["id"].isin([1, 2])])
    assert gap["month"].tolist() == ["2026-10", "2026-11", "2026-12"]
    assert gap["records"].tolist() == [1, 0, 1]


def test_monthly_counts_empty_frame():
    counts = analytics.monthly_counts(analytics.records_to_frame([]))
    assert counts.empty
    assert list(counts.columns) == ["month", "records"]


def test_figures_for_empty_data_are_none():
    empty = analytics.records_to_frame([])
    assert analytics.category_bar_figure(empty) is None
    assert analytics.monthly_bar_figure(empty) is None
    assert analytics.measurement_line_figure(analytics.measurement_series(empty, "Weight"), "Weight") is None


def test_figures_for_real_data(frame):
    assert isinstance(analytics.category_bar_figure(frame), Figure)
    assert isinstance(analytics.monthly_bar_figure(frame), Figure)
    series = analytics.measurement_series(frame, "Weight")
    assert isinstance(analytics.measurement_line_figure(series, "Weight"), Figure)


def test_display_table_formats_dates(frame):
    table = analytics.display_table(frame)
    assert list(table.columns) == ["Date", "Category", "Title", "Measurement", "Value", "Unit"]
    assert table["Date"].iloc[0] == "2026-10-01"


def test_sample_data_loads():
    sample = analytics.load_sample_frame()
    assert len(sample) == 30
    assert sample["category"].nunique() == 6
    assert sample["record_date"].notna().all()


def test_sample_data_measurements():
    sample = analytics.load_sample_frame()
    assert analytics.measurement_names(sample) == ["Fasting glucose", "Resting pulse", "Steps", "Weight"]
    assert len(analytics.measurement_series(sample, "Weight")) == 14
    assert len(analytics.measurement_series(sample, "Steps")) == 6  # one Steps row has no value
    assert analytics.count_missing_measurements(sample) == 1
    weight = analytics.describe_measurements(analytics.measurement_series(sample, "Weight"))
    assert weight["maximum"] == pytest.approx(72.4)
    assert weight["minimum"] == pytest.approx(70.1)


def test_missing_sample_file_raises_clear_error(tmp_path):
    with pytest.raises(analytics.AnalyticsError):
        analytics.load_sample_frame(tmp_path / "does_not_exist.csv")


def test_unreadable_sample_file_raises_clear_error(tmp_path):
    empty_file = tmp_path / "empty.csv"
    empty_file.write_text("", encoding="utf-8")
    with pytest.raises(analytics.AnalyticsError):
        analytics.load_sample_frame(empty_file)