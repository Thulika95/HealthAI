"""Display helpers that turn database rows into things a page can show.

No Streamlit and no SQL here, so these functions are easy to test.
"""

import pandas as pd

DISPLAY_COLUMNS = ["ID", "Date", "Category", "Title", "Measurement", "Notes"]


def format_measurement(record: dict) -> str:
    """Return text like 'Systolic BP: 120 mmHg', or '' when the record has no measurement."""
    value = record.get("measurement_value")
    if value is None:
        return ""
    text = f"{value:.10g}"  # 120.0 -> '120', 0.1 + 0.2 -> '0.3'
    unit = record.get("measurement_unit")
    if unit:
        text += f" {unit}"
    name = record.get("measurement_name")
    if name:
        text = f"{name}: {text}"
    return text


def records_to_dataframe(records: list[dict]) -> pd.DataFrame:
    """Convert a list of record dicts to a display table (empty list gives an empty table)."""
    rows = [
        {
            "ID": record["id"],
            "Date": record["record_date"],
            "Category": record["category"],
            "Title": record["title"],
            "Measurement": format_measurement(record),
            "Notes": record.get("notes") or "",
        }
        for record in records
    ]
    return pd.DataFrame(rows, columns=DISPLAY_COLUMNS)