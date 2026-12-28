"""Health Records page: add, view, edit and delete records stored in SQLite."""

from datetime import date

import streamlit as st

from database import db, records_db
from services import privacy_service
from utils.constants import (
    MAX_MEASUREMENT_NAME_LENGTH,
    MAX_MEASUREMENT_UNIT_LENGTH,
    MAX_NOTES_LENGTH,
    MAX_TITLE_LENGTH,
    RECORD_CATEGORIES,
)
from utils.helpers import records_to_dataframe
from utils.auth_guard import require_user
from utils.ui import show_fictional_warning, flash, setup_page, show_disclaimer, show_flash
from utils.validators import ValidationError

MIN_DATE = date(1900, 1, 1)
MAX_DATE = date(2100, 12, 31)


def refuse_identifiers(fields: dict) -> None:
    """Raise ValidationError if any typed text looks like it identifies someone."""
    found = privacy_service.find_identifiers(
        fields.get("title"), fields.get("notes"), fields.get("measurement_name"), fields.get("measurement_unit")
    )
    if found:
        raise ValidationError([privacy_service.refusal_message(found)])


def show_validation_errors(error: ValidationError) -> None:
    """Show every validation problem as its own red message."""
    for message in error.errors:
        st.error(message)


def stored_date_or_today(record: dict) -> date:
    """Read the saved date of a record, falling back to today if it is missing or odd."""
    try:
        saved = date.fromisoformat(record["record_date"])
    except (KeyError, TypeError, ValueError):
        return date.today()
    return min(max(saved, MIN_DATE), MAX_DATE)


def record_form_fields(key_prefix: str, record: dict | None = None) -> dict:
    """Draw the record input widgets (call inside st.form) and return their values.

    The returned keys match the parameter names of db.create_record / db.update_record.
    key_prefix keeps the widgets of different forms (or different records) separate.
    """
    record = record or {}
    category = record.get("category")
    category_index = RECORD_CATEGORIES.index(category) if category in RECORD_CATEGORIES else 0
    saved_value = record.get("measurement_value")

    title = st.text_input(
        "Title *", value=record.get("title", ""), max_chars=MAX_TITLE_LENGTH, key=f"{key_prefix}_title"
    )
    left, right = st.columns(2)
    category = left.selectbox(
        "Category *", RECORD_CATEGORIES, index=category_index, key=f"{key_prefix}_category"
    )
    record_date = right.date_input(
        "Date *",
        value=stored_date_or_today(record),
        min_value=MIN_DATE,
        max_value=MAX_DATE,
        key=f"{key_prefix}_date",
    )
    notes = st.text_area(
        "Notes", value=record.get("notes") or "", max_chars=MAX_NOTES_LENGTH, key=f"{key_prefix}_notes"
    )
    st.caption("Optional measurement, for example: Systolic BP / 120 / mmHg")
    name_col, value_col, unit_col = st.columns(3)
    measurement_name = name_col.text_input(
        "Measurement name",
        value=record.get("measurement_name") or "",
        max_chars=MAX_MEASUREMENT_NAME_LENGTH,
        key=f"{key_prefix}_mname",
    )
    measurement_value = value_col.text_input(
        "Value",
        value="" if saved_value is None else f"{saved_value:.10g}",
        key=f"{key_prefix}_mvalue",
    )
    measurement_unit = unit_col.text_input(
        "Unit",
        value=record.get("measurement_unit") or "",
        max_chars=MAX_MEASUREMENT_UNIT_LENGTH,
        key=f"{key_prefix}_munit",
    )
    return {
        "title": title,
        "category": category,
        "record_date": record_date,
        "notes": notes,
        "measurement_name": measurement_name,
        "measurement_value": measurement_value,
        "measurement_unit": measurement_unit,
    }


def render_view_tab() -> None:
    """List saved records, optionally filtered by category."""
    choice = st.selectbox("Filter by category", ["All"] + RECORD_CATEGORIES, key="view_filter")
    try:
        records = records_db.list_records(USER_ID, category=None if choice == "All" else choice)
    except db.DatabaseError as error:
        st.error(str(error))
        return
    if not records:
        st.info("No records yet. Open the Add tab to create your first record.")
        return
    st.dataframe(records_to_dataframe(records), hide_index=True, width="stretch")
    st.caption(f"{len(records)} record(s) shown.")


def render_add_tab() -> None:
    """Form for creating a record. The form resets itself after a successful save."""
    st.caption("Saved to your account. Use fictional data only.")
    version = st.session_state.setdefault("add_form_version", 0)
    with st.form(f"add_form_{version}"):
        fields = record_form_fields(f"add{version}")
        submitted = st.form_submit_button("Save record", type="primary")
    if not submitted:
        return
    try:
        refuse_identifiers(fields)
        new_id = records_db.create_record(USER_ID, **fields)
    except ValidationError as error:
        show_validation_errors(error)
    except db.DatabaseError as error:
        st.error(str(error))
    else:
        st.session_state["add_form_version"] = version + 1  # new widget keys = empty form
        flash("success", f"Record #{new_id} saved.")
        st.rerun()


def choose_record(select_key: str, label: str) -> dict | None:
    """Show a dropdown of saved records. Returns the chosen record, or None if there are none."""
    try:
        records = records_db.list_records(USER_ID)
    except db.DatabaseError as error:
        st.error(str(error))
        return None
    if not records:
        st.info("No records yet. Open the Add tab to create one.")
        return None
    options = {r["id"]: f"#{r['id']} | {r['record_date']} | {r['title']}" for r in records}
    # A deleted record's id may still be remembered; forget it before drawing the dropdown.
    if st.session_state.get(select_key) not in options:
        st.session_state.pop(select_key, None)
    chosen_id = st.selectbox(label, list(options.keys()), format_func=options.get, key=select_key)
    return next(r for r in records if r["id"] == chosen_id)


def render_edit_tab() -> None:
    """Form for changing an existing record."""
    record = choose_record("edit_select", "Choose a record to edit")
    if record is None:
        return
    with st.form(f"edit_form_{record['id']}"):
        fields = record_form_fields(f"edit{record['id']}", record)
        submitted = st.form_submit_button("Save changes", type="primary")
    if not submitted:
        return
    try:
        refuse_identifiers(fields)
        found = records_db.update_record(USER_ID, record["id"], **fields)
    except ValidationError as error:
        show_validation_errors(error)
    except db.DatabaseError as error:
        st.error(str(error))
    else:
        if found:
            flash("success", f"Record #{record['id']} updated.")
        else:
            flash("error", f"Record #{record['id']} no longer exists.")
        st.rerun()


def render_delete_tab() -> None:
    """Delete one record, only after the user ticks a confirmation box."""
    record = choose_record("delete_select", "Choose a record to delete")
    if record is None:
        return
    st.write(f"**{record['title']}** ({record['category']}, {record['record_date']})")
    confirmed = st.checkbox(
        "I understand this permanently deletes the record.", key=f"delete_confirm_{record['id']}"
    )
    if not st.button("Delete record", type="primary", disabled=not confirmed):
        return
    try:
        found = records_db.delete_record(USER_ID, record["id"])
    except db.DatabaseError as error:
        st.error(str(error))
    else:
        if found:
            flash("success", f"Record #{record['id']} deleted.")
        else:
            flash("error", f"Record #{record['id']} no longer exists.")
        st.rerun()


# ----- Page layout (Streamlit re-runs this whole script on every interaction) -----
setup_page("Health Records", "📋")
st.title("📋 Health Records")
show_disclaimer()
USER_ID = require_user()
show_fictional_warning()
show_flash()

view_tab, add_tab, edit_tab, delete_tab = st.tabs(["View", "Add", "Edit", "Delete"])
with view_tab:
    render_view_tab()
with add_tab:
    render_add_tab()
with edit_tab:
    render_edit_tab()
with delete_tab:
    render_delete_tab()