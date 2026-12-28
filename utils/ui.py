"""Small Streamlit helpers shared by every page.

Only pages import this module. Services and the database layer must never
import it, because they have to stay testable without Streamlit.
"""

import streamlit as st

from database import db

DISCLAIMER_TEXT = (
    "**Educational prototype. Use fictional data only.** HealthAI does not diagnose, "
    "treat or prescribe and is not a substitute for professional medical advice. In an emergency, contact "
    "your local emergency services immediately."
)


def setup_page(title: str, icon: str) -> None:
    """Configure the browser tab. Must be the first Streamlit call on a page."""
    st.set_page_config(page_title=f"{title} - HealthAI", page_icon=icon, layout="wide")


def show_disclaimer() -> None:
    """Show the medical disclaimer banner."""
    st.warning(DISCLAIMER_TEXT)


def ensure_database() -> None:
    """Create the database and tables if needed. Stops the page with a message on failure."""
    try:
        db.init_database()
    except db.DatabaseError as error:
        st.error(str(error))
        st.stop()


def flash(kind: str, message: str) -> None:
    """Remember a message so it is shown after the next page refresh (st.rerun)."""
    st.session_state["flash"] = (kind, message)


def show_flash() -> None:
    """Show (and then forget) a message stored by flash()."""
    item = st.session_state.pop("flash", None)
    if item is None:
        return
    kind, message = item
    show = {"success": st.success, "error": st.error, "info": st.info}.get(kind, st.info)
    show(message)


def show_fictional_warning() -> None:
    """Shown wherever the user can type something that is saved or sent."""
    st.warning(
        "**Fictional data only.** Never enter real patient information, names, contact details "
        "or ID numbers. The app can block only some obvious identifiers."
    )
