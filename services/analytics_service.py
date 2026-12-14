"""Analytics helpers: pandas shapes the data, Plotly draws the charts.

No Streamlit and no SQL in this file, so everything here can be tested directly.
Everything is descriptive only: it reports what was entered and never says
whether a value is healthy or unhealthy.
"""

from datetime import timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
from plotly.graph_objects import Figure

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DATA_PATH = PROJECT_ROOT / "data" / "sample_data.csv"

ANALYTICS_COLUMNS = [
    "id",
    "record_date",
    "category",
    "title",
    "measurement_name",
    "measurement_value",
    "measurement_unit",
]
CHART_COLORS = ["#0E9F8E", "#2F80ED", "#56CCF2", "#27AE60", "#9B51E0", "#F2994A", "#828282"]


class AnalyticsError(Exception):
    """Raised when analytics data cannot be loaded. The message is safe to show to the user."""


# ---------- Loading and cleaning ----------

def clean_records_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a tidy copy with the expected columns and correct data types.

    - Missing columns are added (filled with empty values).
    - record_date becomes a real date type; rows whose date cannot be read are dropped,
      because they cannot be placed on a timeline.
    - measurement_value becomes a number; text that is not a number becomes NaN (missing).
    """
    result = frame.reindex(columns=ANALYTICS_COLUMNS).copy()
    result["record_date"] = pd.to_datetime(result["record_date"], format="ISO8601", errors="coerce")
    result["measurement_value"] = pd.to_numeric(result["measurement_value"], errors="coerce")
    result = result.dropna(subset=["record_date"])
    return result.reset_index(drop=True)


def records_to_frame(records: list[dict]) -> pd.DataFrame:
    """Turn the list of dicts from db.list_records() into an analytics table (may be empty)."""
    return clean_records_frame(pd.DataFrame(records))


def load_sample_frame(path: str | Path = SAMPLE_DATA_PATH) -> pd.DataFrame:
    """Load the fictional sample records from a CSV file."""
    try:
        raw = pd.read_csv(path)
    except FileNotFoundError as error:
        raise AnalyticsError(f"Sample data file not found: {path}") from error
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError, OSError) as error:
        raise AnalyticsError(f"Sample data file could not be read: {error}") from error
    return clean_records_frame(raw)


# ---------- Filtering and statistics ----------

def filter_frame(
    frame: pd.DataFrame,
    start_date=None,
    end_date=None,
    categories: list[str] | None = None,
) -> pd.DataFrame:
    """Keep rows inside the date range (both ends included) and the chosen categories.

    categories=None means "do not filter by category"; an empty list means "nothing selected".
    """
    result = frame
    if start_date is not None:
        result = result[result["record_date"] >= pd.Timestamp(start_date)]
    if end_date is not None:
        result = result[result["record_date"] <= pd.Timestamp(end_date)]
    if categories is not None:
        result = result[result["category"].isin(categories)]
    return result.reset_index(drop=True)


def summary_stats(frame: pd.DataFrame, today=None) -> dict:
    """Return simple counts and dates for the summary cards."""
    if frame.empty:
        return {
            "total_records": 0,
            "categories_used": 0,
            "first_date": None,
            "latest_date": None,
            "records_last_30_days": 0,
            "records_with_measurements": 0,
        }
    today_ts = pd.Timestamp(today) if today is not None else pd.Timestamp.today().normalize()
    cutoff = pd.Timestamp(today_ts.date() - timedelta(days=30))
    in_last_30_days = (frame["record_date"] >= cutoff) & (frame["record_date"] <= today_ts)
    return {
        "total_records": int(len(frame)),
        "categories_used": int(frame["category"].nunique()),
        "first_date": frame["record_date"].min().date(),
        "latest_date": frame["record_date"].max().date(),
        "records_last_30_days": int(in_last_30_days.sum()),
        "records_with_measurements": int(frame["measurement_value"].notna().sum()),
    }


def measurement_names(frame: pd.DataFrame) -> list[str]:
    """Names of measurements that have at least one numeric value, sorted A-Z."""
    usable = frame.dropna(subset=["measurement_name", "measurement_value"])
    return sorted(usable["measurement_name"].unique())


def measurement_series(frame: pd.DataFrame, name: str) -> pd.DataFrame:
    """All numeric entries for one measurement name, oldest first."""
    rows = frame[(frame["measurement_name"] == name) & frame["measurement_value"].notna()]
    rows = rows.sort_values("record_date").reset_index(drop=True)
    return rows[["record_date", "measurement_value", "measurement_unit", "title"]]


def _units(series: pd.DataFrame) -> list[str]:
    """Distinct non-empty units found in a measurement series."""
    return sorted({str(unit).strip() for unit in series["measurement_unit"].dropna() if str(unit).strip()})


def describe_measurements(series: pd.DataFrame) -> dict | None:
    """Plain descriptive numbers for one measurement, or None when there are no entries."""
    if series.empty:
        return None
    values = series["measurement_value"]
    return {
        "count": int(values.count()),
        "minimum": float(values.min()),
        "maximum": float(values.max()),
        "average": float(values.mean()),
        "first_value": float(values.iloc[0]),
        "latest_value": float(values.iloc[-1]),
        "units": _units(series),
    }


def count_missing_measurements(frame: pd.DataFrame) -> int:
    """Rows that have a measurement name but no usable number."""
    return int((frame["measurement_name"].notna() & frame["measurement_value"].isna()).sum())


# ---------- Tables for charts ----------

def category_counts(frame: pd.DataFrame) -> pd.DataFrame:
    """Number of records per category, largest first."""
    if frame.empty:
        return pd.DataFrame(columns=["category", "records"])
    return frame["category"].value_counts().rename_axis("category").reset_index(name="records")


def monthly_counts(frame: pd.DataFrame) -> pd.DataFrame:
    """Number of records per calendar month, including months with zero records."""
    if frame.empty:
        return pd.DataFrame(columns=["month", "records"])
    periods = frame["record_date"].dt.to_period("M")
    all_months = pd.period_range(periods.min(), periods.max(), freq="M")
    counts = periods.value_counts().reindex(all_months, fill_value=0).sort_index()
    return pd.DataFrame({"month": [str(month) for month in all_months], "records": counts.to_numpy()})


def display_table(frame: pd.DataFrame) -> pd.DataFrame:
    """A readable version of the data for showing in a table."""
    table = frame[
        ["record_date", "category", "title", "measurement_name", "measurement_value", "measurement_unit"]
    ].copy()
    table["record_date"] = table["record_date"].dt.strftime("%Y-%m-%d")
    return table.rename(
        columns={
            "record_date": "Date",
            "category": "Category",
            "title": "Title",
            "measurement_name": "Measurement",
            "measurement_value": "Value",
            "measurement_unit": "Unit",
        }
    )


# ---------- Charts (each returns None when there is nothing to draw) ----------

def _style(figure: Figure) -> Figure:
    """Apply the shared look to a figure."""
    figure.update_layout(template="plotly_white", margin=dict(l=20, r=20, t=50, b=20), height=360)
    return figure


def category_bar_figure(frame: pd.DataFrame) -> Figure | None:
    """Bar chart of record counts per category."""
    counts = category_counts(frame)
    if counts.empty:
        return None
    figure = px.bar(
        counts,
        x="category",
        y="records",
        color="category",
        color_discrete_sequence=CHART_COLORS,
        title="Records by category",
    )
    figure.update_layout(showlegend=False, xaxis_title=None, yaxis_title="Records")
    figure.update_yaxes(rangemode="tozero")
    return _style(figure)


def monthly_bar_figure(frame: pd.DataFrame) -> Figure | None:
    """Bar chart of record counts per month."""
    counts = monthly_counts(frame)
    if counts.empty:
        return None
    figure = px.bar(counts, x="month", y="records", title="Records per month")
    figure.update_traces(marker_color=CHART_COLORS[1])
    figure.update_layout(xaxis_title=None, yaxis_title="Records")
    figure.update_yaxes(rangemode="tozero")
    return _style(figure)


def measurement_line_figure(series: pd.DataFrame, name: str) -> Figure | None:
    """Line chart of one measurement over time (values exactly as entered)."""
    if series.empty:
        return None
    units = _units(series)
    y_label = f"{name} ({units[0]})" if len(units) == 1 else name
    figure = px.line(
        series,
        x="record_date",
        y="measurement_value",
        markers=True,
        hover_data=["title"],
        title=f"{name} over time (values as entered)",
    )
    figure.update_traces(line_color=CHART_COLORS[0])
    figure.update_layout(xaxis_title=None, yaxis_title=y_label)
    return _style(figure)