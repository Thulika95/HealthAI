"""Tests for the report service (services/report_service.py).

Every test file is built in memory from fictional text. Nothing is read from or
written to disk, so no real documents are ever involved.
"""

import io
import zipfile

import pytest
from docx import Document
from pypdf import PdfWriter

from services import report_service as reports


# ---------- Builders for fictional test files ----------

def build_text_pdf(lines: list[str]) -> bytes:
    """Build a tiny valid one-page PDF that contains the given (plain ASCII) text lines."""
    escaped = [line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for line in lines]
    content = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({line}) Tj T*" for line in escaped) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    output = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref_position = len(output)
    output += f"xref\n0 {len(objects) + 1}\n".encode("ascii")
    output += b"0000000000 65535 f \n"
    for offset in offsets:
        output += f"{offset:010d} 00000 n \n".encode("ascii")
    output += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_position}\n%%EOF\n"
    ).encode("ascii")
    return output


def build_blank_pdf(pages: int = 1) -> bytes:
    """Build a valid PDF whose pages contain no text at all."""
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def build_encrypted_pdf() -> bytes:
    """Build a password-protected PDF (may fail if pypdf needs an optional package)."""
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.encrypt("fictional-password")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def build_docx(paragraphs: list[str], table_rows: list[list[str]] | None = None) -> bytes:
    """Build a Word document with the given paragraphs, then an optional table."""
    document = Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    if table_rows:
        table = document.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for row_number, row in enumerate(table_rows):
            for column_number, text in enumerate(row):
                table.cell(row_number, column_number).text = text
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# ---------- validate_upload ----------

def test_validate_upload_accepts_pdf():
    assert reports.validate_upload("report.PDF", build_text_pdf(["Fictional report"])) == "pdf"


def test_validate_upload_accepts_docx():
    assert reports.validate_upload("notes.docx", build_docx(["Fictional notes"])) == "docx"


@pytest.mark.parametrize("name", ["notes.txt", "scan.png", "report.pdf.exe", "noextension", ".docx"])
def test_validate_upload_rejects_unsupported_extension(name):
    with pytest.raises(reports.ReportError, match="(?i)unsupported"):
        reports.validate_upload(name, b"%PDF-1.4 content")


def test_validate_upload_rejects_empty_file():
    with pytest.raises(reports.ReportError, match="(?i)empty"):
        reports.validate_upload("report.pdf", b"")


def test_validate_upload_rejects_oversized_file():
    with pytest.raises(reports.ReportError, match="(?i)limit"):
        reports.validate_upload("big.pdf", b"%PDF-" + b"x" * 200, max_bytes=100)


def test_validate_upload_rejects_fake_pdf():
    with pytest.raises(reports.ReportError, match="not a PDF"):
        reports.validate_upload("fake.pdf", b"This is plain text, not a PDF.")


def test_validate_upload_rejects_fake_docx():
    with pytest.raises(reports.ReportError, match="not a Word document"):
        reports.validate_upload("fake.docx", b"This is plain text, not a Word file.")


def test_validate_upload_rejects_blank_file_name():
    with pytest.raises(reports.ReportError, match="(?i)no usable name"):
        reports.validate_upload("", b"%PDF-1.4")
    with pytest.raises(reports.ReportError, match="(?i)no usable name"):
        reports.validate_upload("   ", b"%PDF-1.4")


# ---------- PDF extraction ----------

def test_extract_pdf_text():
    data = build_text_pdf(["Fictional lab report", "Hemoglobin sample value"])
    result = reports.extract_text("lab.pdf", data)
    assert "Fictional lab report" in result.text
    assert "Hemoglobin sample value" in result.text
    assert result.file_type == "pdf"
    assert result.page_count == 1
    assert result.character_count == len(result.text)
    assert result.truncated is False


def test_pdf_without_text_is_reported():
    with pytest.raises(reports.ReportError, match="(?i)no readable text"):
        reports.extract_text("blank.pdf", build_blank_pdf())


def test_corrupted_pdf_is_reported():
    with pytest.raises(reports.ReportError):
        reports.extract_text("broken.pdf", b"%PDF-1.4\nthis is not a real pdf structure")


def test_encrypted_pdf_is_rejected():
    try:
        data = build_encrypted_pdf()
    except Exception as error:  # pypdf may need an optional package to create encrypted files
        pytest.skip(f"pypdf could not create an encrypted PDF in this environment: {error}")
    with pytest.raises(reports.ReportError, match="password-protected"):
        reports.extract_text("locked.pdf", data)


# ---------- DOCX extraction ----------

def test_extract_docx_text_with_paragraph_and_table():
    data = build_docx(
        ["Fictional visit notes"],
        [["Test", "Value", "Unit"], ["Hemoglobin", "13.5", "g/dL (sample)"]],
    )
    result = reports.extract_text("notes.docx", data)
    assert result.file_type == "docx"
    assert result.page_count is None
    assert "Fictional visit notes" in result.text
    assert "Hemoglobin | 13.5 | g/dL (sample)" in result.text


def test_empty_docx_is_reported():
    with pytest.raises(reports.ReportError, match="(?i)no readable text"):
        reports.extract_text("empty.docx", build_docx([]))


def test_corrupted_docx_is_reported():
    with pytest.raises(reports.ReportError):
        reports.extract_text("broken.docx", b"PK\x03\x04" + b"not really a zip file" * 5)


def test_zip_that_is_not_a_word_document_is_rejected():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("hello.txt", "just a text file")
    with pytest.raises(reports.ReportError, match="not a valid Word document"):
        reports.extract_text("archive.docx", buffer.getvalue())


def test_old_or_protected_word_format_is_explained():
    data = reports.OLE_SIGNATURE + b"\x00" * 64
    with pytest.raises(reports.ReportError, match="password-protected"):
        reports.extract_text("old.docx", data)


# ---------- Limits ----------

def test_long_text_is_truncated(monkeypatch):
    monkeypatch.setattr(reports, "MAX_EXTRACTED_CHARS", 50)
    result = reports.extract_text("long.docx", build_docx(["x" * 200]))
    assert result.truncated is True
    assert len(result.text) == 50
    assert result.character_count == 50


def test_pdf_with_too_many_pages_is_rejected(monkeypatch):
    monkeypatch.setattr(reports, "MAX_PDF_PAGES", 1)
    with pytest.raises(reports.ReportError, match="pages"):
        reports.extract_text("long.pdf", build_blank_pdf(pages=2))


def test_docx_that_unpacks_too_large_is_rejected(monkeypatch):
    monkeypatch.setattr(reports, "MAX_UNCOMPRESSED_BYTES", 10)
    with pytest.raises(reports.ReportError, match="unpacked"):
        reports.extract_text("big.docx", build_docx(["Fictional notes"]))


# ---------- Configuration ----------

def test_max_upload_bytes_default_and_custom(monkeypatch):
    monkeypatch.delenv("MAX_UPLOAD_MB", raising=False)
    assert reports.get_max_upload_bytes() == 10 * 1024 * 1024
    monkeypatch.setenv("MAX_UPLOAD_MB", "2")
    assert reports.get_max_upload_bytes() == 2 * 1024 * 1024


@pytest.mark.parametrize("bad_value", ["abc", "0", "-5"])
def test_invalid_max_upload_setting_is_reported(monkeypatch, bad_value):
    monkeypatch.setenv("MAX_UPLOAD_MB", bad_value)
    with pytest.raises(reports.ReportError, match="MAX_UPLOAD_MB"):
        reports.get_max_upload_bytes()


# ---------- Safety and privacy ----------

def test_file_name_is_reduced_to_its_last_part():
    result = reports.extract_text("../../secret/evil.pdf", build_text_pdf(["Fictional report"]))
    assert result.file_name == "evil.pdf"


def test_extraction_writes_no_files(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    reports.extract_text("report.pdf", build_text_pdf(["Fictional report"]))
    reports.extract_text("notes.docx", build_docx(["Fictional notes"]))
    assert list(tmp_path.iterdir()) == []