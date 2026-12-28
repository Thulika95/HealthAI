"""HealthAI entry point: shows login pages to visitors and the app to signed-in users."""

import streamlit as st

from utils.auth_guard import current_user, end_session, prepare

prepare()
user = current_user()

if user is None:
    pages = [
        st.Page("views/login.py", title="Log in", icon="🔑", default=True),
        st.Page("views/register.py", title="Register", icon="📝"),
    ]
else:
    pages = [
        st.Page("views/dashboard.py", title="Dashboard", icon="🩺", default=True),
        st.Page("pages/1_Health_Assistant.py", title="Health Assistant", icon="🤖"),
        st.Page("pages/2_Health_Records.py", title="Health Records", icon="📋"),
        st.Page("pages/3_Health_Analytics.py", title="Health Analytics", icon="📊"),
        st.Page("pages/4_Medical_Reports.py", title="Medical Reports", icon="📄"),
        st.Page("pages/5_Health_Guides.py", title="Health Guides", icon="🧭"),
        st.Page("pages/6_Privacy_and_Data.py", title="Privacy and Data", icon="🔒"),
    ]

selected = st.navigation(pages)
if user is not None:
    st.sidebar.caption(f"Signed in as {user['username']}")
    if st.sidebar.button("Log out", key="logout"):
        end_session()
        st.rerun()
selected.run()
