"""Headless smoke test for the Medical Reports page."""


def test_reports_page_shows_upload_prompt(signed_in):
    app = signed_in("pages/4_Medical_Reports.py")
    assert not app.exception, [error.value for error in app.exception]
    assert "Medical Reports" in app.title[0].value
    assert any("Upload" in info.value for info in app.info)
