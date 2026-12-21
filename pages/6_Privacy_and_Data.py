"""Privacy and Data page: see what is stored, read the privacy notes, delete everything."""

import streamlit as st

from database import data_admin, db
from utils.ui import ensure_database, flash, setup_page, show_disclaimer, show_flash

CONFIRM_WORD = "DELETE"
GUIDE_RESULT_KEYS = ("result_symptom", "result_care")


def render_summary(summary: dict) -> None:
    """Show how much is stored and where."""
    first, second, third = st.columns(3)
    first.metric("Health records", summary["health_records"])
    second.metric("Chat messages", summary["chat_messages"])
    third.metric("Database size", f"{summary['database_size_bytes'] / 1024:.0f} KB")
    st.caption(f"Stored in this file on your computer: {summary['database_path']}")


def render_policy() -> None:
    """Plain-language privacy notes, including the limits."""
    st.subheader("How your data is handled")
    st.markdown(
        """
- **Stored on this computer:** the health records you add and your assistant chat history, in a
  local database file. The file is **not encrypted** and there is **no login**, so anyone who can
  use this computer account can read it.
- **Not stored:** uploaded reports and their extracted text (they are processed in memory), what you
  type into the Health Guides, and API keys (those live only in your private `.env` file).
- **Sent over the internet only if you connect an online AI provider** such as Gemini: your question
  and recent chat messages. With a local provider such as Ollama, nothing leaves this computer.
- **Sample data** on the Analytics page is fictional and is not saved.
- **Deleting** removes every record and chat message and compacts the database file. It cannot erase
  copies that exist elsewhere, such as backups, cloud-synced folders or disk remnants.
        """
    )


def render_delete() -> None:
    """Delete everything, after the user types the confirmation word."""
    st.subheader("Delete all my data")
    st.warning("This permanently deletes all health records and all chat messages. It cannot be undone.")
    version = st.session_state.setdefault("delete_all_version", 0)
    typed = st.text_input(f"Type {CONFIRM_WORD} to confirm", key=f"delete_all_confirm_{version}")
    if not st.button("Delete all my data", type="primary", disabled=typed.strip() != CONFIRM_WORD):
        return
    try:
        result = data_admin.delete_all_data()
    except db.DatabaseError as error:
        st.error(str(error))
        return
    for key in GUIDE_RESULT_KEYS:
        st.session_state.pop(key, None)
    st.session_state["delete_all_version"] = version + 1
    message = (
        f"Deleted {result['health_records']} record(s) and {result['chat_messages']} chat message(s)."
    )
    if not result["compacted"]:
        message += " The database file could not be compacted, so removed text may remain inside it."
    flash("success", message)
    st.rerun()


def main() -> None:
    """Build the Privacy and Data page."""
    setup_page("Privacy and Data", "🔒")
    st.title("🔒 Privacy and Data")
    show_disclaimer()
    ensure_database()
    show_flash()
    try:
        summary = data_admin.get_data_summary()
    except db.DatabaseError as error:
        st.error(str(error))
        return
    render_summary(summary)
    render_policy()
    render_delete()


main()