"""Headless smoke test for the Medical Reports page (Streamlit AppTest)."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORTS_PAGE = str(PROJECT_ROOT / "pages" / "4_Medical_Reports.py")


def test_reports_page_shows_upload_prompt():
    app = AppTest.from_file(REPORTS_PAGE, default_timeout=30)
    app.run()
    assert not app.exception, [error.value for error in app.exception]
    assert "Medical Reports" in app.title[0].value
    assert any("Upload" in info.value for info in app.info)