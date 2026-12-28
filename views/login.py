"""Login page."""

import streamlit as st

from database.db import DatabaseError
from services import auth_service
from utils.auth_guard import client_ip, prepare, session_key, start_session
from utils.ui import setup_page, show_disclaimer

setup_page("Log in", "🔑")
st.title("🔑 Log in to HealthAI")
show_disclaimer()
prepare()

with st.form("login_form"):
    username = st.text_input("Username", max_chars=32, key="login_username")
    password = st.text_input("Password", type="password", max_chars=128, key="login_password")
    submitted = st.form_submit_button("Log in", type="primary")
st.caption("Refreshing the browser tab logs you out.")

if submitted:
    try:
        user = auth_service.authenticate(username, password, session_key(), client_ip())
    except (auth_service.AuthError, DatabaseError) as error:
        st.error(str(error))
    else:
        start_session(user)
        st.rerun()
