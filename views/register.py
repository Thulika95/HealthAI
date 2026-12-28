"""Invite-only registration page."""

import streamlit as st

from database.db import DatabaseError
from services import auth_service
from utils.auth_guard import client_ip, prepare, session_key, start_session
from utils.ui import setup_page, show_disclaimer
from utils.validators import ValidationError

AGREEMENT = (
    "I am 18 or older, I am not in the EEA, the UK or Switzerland, and I will enter only "
    "fictional data."
)

setup_page("Register", "📝")
st.title("📝 Create an account")
show_disclaimer()
prepare()

with st.form("register_form"):
    invite = st.text_input("Invite code", type="password", key="register_invite")
    username = st.text_input("Username", max_chars=32, help="Do not use your real name.", key="register_username")
    password = st.text_input("Password (at least 15 characters)", type="password", max_chars=128, key="register_password")
    confirmation = st.text_input("Repeat password", type="password", max_chars=128, key="register_confirmation")
    agreed = st.checkbox(AGREEMENT, key="register_agreed")
    submitted = st.form_submit_button("Create account", type="primary")
st.caption("There is no password reset. Store your password safely.")

if submitted:
    try:
        user = auth_service.register(
            username, password, confirmation, invite, agreed, session_key(), client_ip()
        )
    except ValidationError as error:
        for message in error.errors:
            st.error(message)
    except (auth_service.AuthError, DatabaseError) as error:
        st.error(str(error))
    else:
        start_session(user)
        st.rerun()
