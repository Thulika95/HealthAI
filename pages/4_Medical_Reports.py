"""Medical Reports page: upload a PDF or DOCX report and review the text extracted from it.

The file is processed in memory only. Nothing is saved to disk or to the database,
nothing is sent to an external service, and the text is not interpreted.
"""

import json
from pathlib import Path

import streamlit as st

from services import report_service
from utils.auth_guard import require_user
from utils.config import is_cloud
from utils.ui import setup_page, show_disclaimer

SAMPLES_PATH = Path(__file__).resolve().parent.parent / "data" / "sample_reports.json"


def show_privacy_notice() -> None:
    """Explain what happens to an uploaded file."""
    st.info(
        "**Privacy:** the file is read in memory to extract its text. HealthAI does not save the "
        "file or its text to disk or to the database, and does not send it to any online service. "
        "Use fictional documents for demos, and only upload documents you are comfortable having "
        "on this computer."
    )


def show_result(result: report_service.ExtractionResult) -> None:
    """Show the extracted text and some basic facts about the file."""
    st.success(f"Text extracted from {result.file_name}.")
    first, second, third, fourth = st.columns(4)
    first.metric("File type", result.file_type.upper())
    second.metric("Pages", result.page_count if result.page_count is not None else "n/a")
    third.metric("Characters", f"{result.character_count:,}")
    fourth.metric("Words", f"{len(result.text.split()):,}")

    if result.truncated:
        st.warning(
            f"The document is very long, so only the first {report_service.MAX_EXTRACTED_CHARS:,} "
            "characters are shown."
        )
    st.warning(
        "**This is raw text, not an interpretation.** HealthAI cannot tell you what a report means. "
        "Please discuss your results with a healthcare professional."
    )
    st.text_area("Extracted text (for your review)", value=result.text, height=420, disabled=True)
    st.caption(
        "Extraction can miss tables, images, columns and handwriting. Compare it with the original file."
    )


def show_samples() -> None:
    """Cloud mode: no upload control at all, only built-in fictional reports."""
    st.info(
        "**Demo mode:** file upload is switched off so that real medical documents cannot be "
        "sent to this website. Choose a fictional sample."
    )
    samples = json.loads(SAMPLES_PATH.read_text(encoding="utf-8"))
    choice = st.selectbox("Sample report", [s["title"] for s in samples], key="sample_report")
    text = next(s["text"] for s in samples if s["title"] == choice)
    st.text_area("Report text (fictional)", value=text, height=320, disabled=True)


def main() -> None:
    """Build the Medical Reports page."""
    setup_page("Medical Reports", "📄")
    st.title("📄 Medical Reports")
    show_disclaimer()
    require_user()
    if is_cloud():
        show_samples()
        return
    show_privacy_notice()

    try:
        max_megabytes = report_service.get_max_upload_bytes() / (1024 * 1024)
    except report_service.ReportError as error:
        st.error(str(error))
        return

    uploaded = st.file_uploader(
        f"Upload a PDF or DOCX report (up to {max_megabytes:g} MB)",
        type=["pdf", "docx"],
        accept_multiple_files=False,
    )
    if uploaded is None:
        st.info("Upload a file to extract its text. Use fictional documents for demos.")
        return

    try:
        result = report_service.extract_text(uploaded.name, uploaded.getvalue())
    except report_service.ReportError as error:
        st.error(str(error))
        return
    show_result(result)


main()