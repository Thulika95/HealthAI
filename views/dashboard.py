"""HealthAI home dashboard: summary cards, recent records and a feature overview."""

import streamlit as st

from database import db, records_db
from services import analytics_service as analytics
from utils.auth_guard import require_user
from utils.helpers import records_to_dataframe
from utils.ui import setup_page, show_disclaimer


def render_overview() -> None:
    """Honest feature overview: says which parts exist and which are still to come."""
    st.subheader("What you can do here")
    first, second, third, fourth = st.columns(4)
    first.markdown("**📋 Health Records**\n\nAdd, edit and delete your own records. *Available.*")
    second.markdown(
        "**📊 Health Analytics**\n\nStatistics and charts from your records or clearly labelled "
        "sample data. *Available.*"
    )
    third.markdown("**🤖 Health Assistant**\n\nEducational questions and answers. *Available.*")
    fourth.markdown("**📄 Medical Reports**\n\nPDF and DOCX text extraction. *Available.*")
    st.caption("Use the sidebar on the left to open a section.")


def main() -> None:
    """Build the dashboard page."""
    setup_page("Dashboard", "🩺")
    st.title("🩺 HealthAI – Intelligent Healthcare Assistant")
    st.caption(
        "Educational health information and personal record keeping. "
        "Your records are private to your account."
    )
    show_disclaimer()
    user_id = require_user()

    try:
        records = records_db.list_records(user_id)
    except db.DatabaseError as error:
        st.error(str(error))
        return

    frame = analytics.records_to_frame(records)
    stats = analytics.summary_stats(frame)

    first, second, third, fourth = st.columns(4)
    first.metric("Saved records", stats["total_records"])
    second.metric("Categories used", stats["categories_used"])
    third.metric("Records in last 30 days", stats["records_last_30_days"])
    fourth.metric("Latest record date", str(stats["latest_date"]) if stats["latest_date"] else "-")

    left, right = st.columns(2)
    with left:
        st.subheader("Recent records")
        if records:
            st.dataframe(records_to_dataframe(records[:5]), hide_index=True, width="stretch")
        else:
            st.info("No records yet. Open **Health Records** in the sidebar to add your first one.")
    with right:
        st.subheader("Records by category")
        figure = analytics.category_bar_figure(frame)
        if figure is not None:
            st.plotly_chart(figure, width="stretch", key="dashboard_category_chart")
        else:
            st.info("Charts appear here once you have saved records. Try the sample data on the Analytics page.")

    render_overview()


main()