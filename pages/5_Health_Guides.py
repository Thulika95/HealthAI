"""Health Guides page: Symptom Guide and Home Care Tips.

Educational only: no diagnosis, no medicine advice. What you type is not saved to the database.
"""

import streamlit as st

from services import ai_service, guide_service, privacy_service, usage_service
from utils.auth_guard import require_user
from utils.config import is_cloud
from utils.ui import setup_page, show_disclaimer, show_fictional_warning

RESULT_KEYS = {"symptom": "result_symptom", "care": "result_care"}


def render_reply(reply: ai_service.AssistantReply) -> None:
    """Show an answer with its source label."""
    if reply.note:
        st.warning(reply.note)
    st.markdown(reply.display_text)
    st.caption(f"Source: {reply.source_label}")


def render_guide(kind, input_label, placeholder, button_label, runner, provider) -> None:
    """One guide: an input box, a button and the latest result (kept in memory only)."""
    result_key = RESULT_KEYS[kind]
    text = st.text_area(
        input_label,
        key=f"input_{kind}",
        max_chars=guide_service.MAX_INPUT_CHARS,
        placeholder=placeholder,
    )
    if st.button(button_label, key=f"run_{kind}", type="primary"):
        found = privacy_service.find_identifiers(text)
        try:
            if found:
                emergency = ai_service.check_emergency(text)
                if emergency is not None:
                    st.error(emergency.message)  # safety help is never withheld
                raise guide_service.GuideInputError(privacy_service.refusal_message(found))
            with st.spinner("Preparing general information..."):
                st.session_state[result_key] = runner(text, provider)
        except guide_service.GuideInputError as error:
            st.session_state.pop(result_key, None)
            st.error(str(error))

    reply = st.session_state.get(result_key)
    if reply is None:
        return
    render_reply(reply)
    if st.button("Clear result", key=f"clear_{kind}"):
        st.session_state.pop(result_key, None)
        st.rerun()


def main() -> None:
    """Build the Health Guides page."""
    setup_page("Health Guides", "🧭")
    st.title("🧭 Health Guides")
    show_disclaimer()
    user_id = require_user()
    show_fictional_warning()

    setup = usage_service.limited_setup(user_id)
    kind, text = guide_service.describe_mode(setup)
    if is_cloud():
        text = text.replace(" Connect a provider in the .env file for general explanations.", "")
    (st.warning if kind == "warning" else st.info)(text)
    st.caption(
        "These guides never diagnose and never recommend medicines. "
        "What you type here is not saved to the database."
    )

    symptom_tab, care_tab = st.tabs(["🩺 Symptom Guide", "🌿 Home Care Tips"])
    with symptom_tab:
        render_guide(
            "symptom",
            "Describe your symptoms",
            "For example: a sore throat and a mild cough since yesterday",
            "Get symptom information",
            guide_service.get_symptom_guide,
            setup.provider,
        )
    with care_tab:
        render_guide(
            "care",
            "Name a common mild health complaint",
            "For example: common cold",
            "Get home care tips",
            guide_service.get_home_care_tips,
            setup.provider,
        )


main()