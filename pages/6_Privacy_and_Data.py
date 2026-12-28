"""Privacy and Data page: export, reset or delete the signed-in user's own data."""

import json

import streamlit as st

from database import db, user_data, users_db
from services import auth_service
from utils.auth_guard import client_ip, end_session, require_user, session_key
from utils.ui import flash, setup_page, show_disclaimer, show_flash

CONFIRM_WORD = "DELETE"


def render_policy() -> None:
    st.subheader("How your data is handled")
    st.markdown(
        """
- **Use fictional data only.** This is an educational prototype, not a medical system.
- **Stored in your account:** your records and assistant chat history. Other users cannot see
  them. They are not encrypted by the app, and whoever runs it can access the database.
- **Not stored:** uploaded reports, what you type into the Health Guides, and API keys.
- **Online AI:** if Gemini is connected, what you ask is sent to Google.
- **Deleting** removes your rows. It cannot erase backups held by the database provider.
        """
    )


def render_reset(user_id: int) -> None:
    st.subheader("Reset demo data")
    st.caption("Replaces your records and chat with fictional sample records.")
    agreed = st.checkbox("Replace my records and chat with sample data.", key="reset_confirm")
    if st.button("Reset demo data", key="reset", disabled=not agreed):
        try:
            added = user_data.reset_demo_data(user_id)
        except db.DatabaseError as error:
            st.error(str(error))
            return
        flash("success", f"Demo data reset: {added} sample records added.")
        st.rerun()


def render_delete_data(user_id: int) -> None:
    st.subheader("Delete all my data")
    st.warning("This permanently deletes your records and chat messages.")
    typed = st.text_input(f"Type {CONFIRM_WORD} to confirm", key="delete_data_confirm")
    if st.button("Delete all my data", key="delete_data", disabled=typed.strip() != CONFIRM_WORD):
        try:
            removed = user_data.delete_user_data(user_id)
        except db.DatabaseError as error:
            st.error(str(error))
            return
        for key in ("result_symptom", "result_care"):
            st.session_state.pop(key, None)
        flash("success", f"Deleted {removed['health_records']} record(s) and {removed['chat_messages']} chat message(s).")
        st.rerun()


def render_delete_account(user_id: int) -> None:
    st.subheader("Delete my account")
    st.caption("Removes your account and everything in it. Enter your password to confirm.")
    password = st.text_input("Password", type="password", key="delete_account_password")
    if st.button("Delete my account", key="delete_account", disabled=not password):
        try:
            username = st.session_state["auth"]["username"]
            auth_service.authenticate(username, password, session_key(), client_ip())
            users_db.delete_user(user_id)
        except (auth_service.AuthError, db.DatabaseError) as error:
            st.error(str(error))
            return
        end_session()
        st.rerun()


def main() -> None:
    setup_page("Privacy and Data", "🔒")
    st.title("🔒 Privacy and Data")
    show_disclaimer()
    user_id = require_user()
    show_flash()
    try:
        data = user_data.export_user_data(user_id)
    except db.DatabaseError as error:
        st.error(str(error))
        return
    first, second = st.columns(2)
    first.metric("Health records", len(data["health_records"]))
    second.metric("Chat messages", len(data["chat_messages"]))
    st.download_button(
        "Download my data", json.dumps(data, indent=2), "healthai_my_data.json", "application/json"
    )
    render_policy()
    render_reset(user_id)
    render_delete_data(user_id)
    render_delete_account(user_id)


main()
