"""Health Analytics page: statistics and charts from saved records or fictional sample data."""

import streamlit as st

from database import db, records_db
from services import analytics_service as analytics
from utils.auth_guard import require_user
from utils.ui import setup_page, show_disclaimer

SOURCE_SAVED = "My saved records"
SOURCE_SAMPLE = "Sample data (fictional)"


def format_number(value: float) -> str:
    """Show 70.0 as '70' and hide floating-point noise."""
    return f"{value:.10g}"


def load_frame(source: str, user_id: int):
    """Load the chosen data source. Returns a table, or None after showing an error."""
    try:
        if source == SOURCE_SAMPLE:
            return analytics.load_sample_frame()
        return analytics.records_to_frame(records_db.list_records(user_id))
    except (analytics.AnalyticsError, db.DatabaseError) as error:
        st.error(str(error))
        return None


def choose_filters(frame, source_key: str):
    """Draw the date and category filters. Returns the filtered table, or None if incomplete."""
    min_date = frame["record_date"].min().date()
    max_date = frame["record_date"].max().date()
    categories = sorted(frame["category"].dropna().unique())

    left, right = st.columns([2, 3])
    # The widget keys include the data bounds, so the filters reset when the data changes.
    selected_range = left.date_input(
        "Date range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
        key=f"range_{source_key}_{min_date}_{max_date}",
    )
    selected_categories = right.multiselect(
        "Categories",
        categories,
        default=categories,
        key=f"categories_{source_key}_{'|'.join(categories)}",
    )
    if len(selected_range) != 2:
        st.info("Pick both a start date and an end date.")
        return None
    return analytics.filter_frame(frame, selected_range[0], selected_range[1], selected_categories)


def render_summary(filtered) -> None:
    """Summary cards for the filtered data."""
    stats = analytics.summary_stats(filtered)
    first, second, third, fourth = st.columns(4)
    first.metric("Records in view", stats["total_records"])
    second.metric("Categories", stats["categories_used"])
    third.metric("Date span", f"{stats['first_date']} to {stats['latest_date']}")
    fourth.metric("With measurements", stats["records_with_measurements"])


def render_charts(filtered) -> None:
    """Records per category and per month."""
    left, right = st.columns(2)
    category_figure = analytics.category_bar_figure(filtered)
    monthly_figure = analytics.monthly_bar_figure(filtered)
    if category_figure is not None:
        left.plotly_chart(category_figure, width="stretch", key="chart_category")
    if monthly_figure is not None:
        right.plotly_chart(monthly_figure, width="stretch", key="chart_monthly")


def render_measurements(filtered) -> None:
    """Trend chart and plain statistics for one chosen measurement."""
    st.subheader("Measurement trends")
    names = analytics.measurement_names(filtered)
    if not names:
        st.info(
            "No numeric measurements in this view. Add a measurement name and value on "
            "the Health Records page."
        )
        return

    name = st.selectbox("Measurement", names)
    series = analytics.measurement_series(filtered, name)
    figure = analytics.measurement_line_figure(series, name)
    if figure is not None:
        st.plotly_chart(figure, width="stretch", key="chart_measurement")

    details = analytics.describe_measurements(series)
    if details is not None:
        first, second, third, fourth, fifth = st.columns(5)
        first.metric("Entries", details["count"])
        second.metric("Lowest entered", format_number(details["minimum"]))
        third.metric("Highest entered", format_number(details["maximum"]))
        fourth.metric("Average", format_number(details["average"]))
        fifth.metric("Latest entered", format_number(details["latest_value"]))
        if len(details["units"]) > 1:
            st.warning(
                "These entries use different units (" + ", ".join(details["units"]) + "). "
                "Values are shown as entered and are not converted."
            )

    missing = analytics.count_missing_measurements(filtered)
    if missing:
        st.caption(f"{missing} record(s) have a measurement name but no value and are left out of the charts.")
    st.caption(
        "Descriptive only: this page shows what was entered. It does not say whether any value "
        "is normal, healthy or a cause for concern. Discuss your results with a healthcare professional."
    )


def main() -> None:
    """Build the Analytics page."""
    setup_page("Health Analytics", "📊")
    st.title("📊 Health Analytics")
    show_disclaimer()
    user_id = require_user()

    source = st.radio("Data source", [SOURCE_SAVED, SOURCE_SAMPLE], horizontal=True)
    is_sample = source == SOURCE_SAMPLE
    frame = load_frame(source, user_id)
    if frame is None:
        return

    if is_sample:
        st.info(
            "You are viewing **sample data (fictional)** from data/sample_data.csv. "
            "None of it comes from your saved records."
        )
    else:
        st.caption(f"Showing your saved records ({len(frame)}).")

    if frame.empty:
        if is_sample:
            st.info("The sample data file has no usable rows.")
        else:
            st.info("No saved records yet. Add some on the Health Records page, or switch to the sample data above.")
        return

    filtered = choose_filters(frame, "sample" if is_sample else "saved")
    if filtered is None:
        return
    if filtered.empty:
        st.info("No records match these filters.")
        return

    render_summary(filtered)
    render_charts(filtered)
    render_measurements(filtered)
    with st.expander("Show the records behind these charts"):
        st.dataframe(analytics.display_table(filtered), hide_index=True, width="stretch")


main()