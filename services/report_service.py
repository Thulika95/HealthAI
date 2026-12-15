"""Report service: validate an uploaded PDF or DOCX and extract its text.

No Streamlit and no SQL here, so everything can be tested directly. Files are
handled as bytes in memory only: nothing is written to disk, nothing is sent
over the network, and the text is not interpreted in any way.
"""

import io
import math
import os
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from dotenv import load_dotenv
from pypdf import PdfReader

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
# Streamlit has its own upload limit (maxUploadSize in .streamlit/config.toml).
# Whichever limit is lower wins, so keep the two settings in step.
DEFAULT_MAX_UPLOAD_MB = 10
MAX_PDF_PAGES = 200
MAX_EXTRACTED_CHARS = 200_000
MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024  # a DOCX is a ZIP; limit its unpacked size

OLE_SIGNATURE = b"\xd0\xcf\x11\xe0"  # old .doc files and password-protected Office files
ZIP_SIGNATURE = b"PK\x03\x04"  # a .docx is a ZIP archive
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

NO_TEXT_MESSAGE = (
    "No readable text was found in this file. It may be a scanned image or contain only "
    "pictures; HealthAI cannot read images (there is no OCR)."
)


class ReportError(Exception):
    """Raised when a file cannot be accepted or read. The message is safe to show to the user."""


@dataclass(frozen=True)
class ExtractionResult:
    """The outcome of a successful extraction."""

    file_name: str
    file_type: str  # "pdf" or "docx"
    text: str
    page_count: int | None  # only known for PDFs
    character_count: int
    truncated: bool


def get_max_upload_bytes() -> int:
    """Return the upload size limit in bytes, from MAX_UPLOAD_MB (default 10)."""
    raw_value = os.getenv("MAX_UPLOAD_MB", "").strip() or str(DEFAULT_MAX_UPLOAD_MB)
    message = "MAX_UPLOAD_MB in the .env file must be a number greater than 0."
    try:
        megabytes = float(raw_value)
    except ValueError as error:
        raise ReportError(message) from error
    if not math.isfinite(megabytes) or megabytes <= 0:
        raise ReportError(message)
    return int(megabytes * 1024 * 1024)


def clean_display_name(filename) -> str:
    """Keep only the final part of a file name, so paths like ../../x.pdf are never shown or used."""
    name = PureWindowsPath(str(filename or "")).name  # understands both / and \ separators
    return _CONTROL_CHARS.sub("", name).strip()


def validate_upload(filename, data: bytes, max_bytes: int | None = None) -> str:
    """Check the file name, size and content signature. Returns "pdf" or "docx".

    Raises ReportError with a plain-language message when the file is not acceptable.
    The signature check matters because a file's extension is only a label that anyone can change.
    """
    name = clean_display_name(filename)
    if not name:
        raise ReportError("The file has no usable name.")
    extension = PureWindowsPath(name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ReportError("Unsupported file type. HealthAI accepts PDF (.pdf) and Word (.docx) files only.")
    if len(data) == 0:
        raise ReportError("The file is empty (0 bytes).")

    limit = max_bytes if max_bytes is not None else get_max_upload_bytes()
    if len(data) > limit:
        raise ReportError(
            f"The file is {len(data) / (1024 * 1024):.1f} MB, which is above the "
            f"{limit / (1024 * 1024):.1f} MB limit."
        )

    if extension == ".pdf":
        if b"%PDF-" not in data[:1024]:
            raise ReportError("This file is named .pdf but its content is not a PDF.")
        return "pdf"
    if data.startswith(OLE_SIGNATURE):
        raise ReportError(
            "This looks like an older-format or password-protected Word file. "
            "HealthAI only opens ordinary .docx files."
        )
    if not data.startswith(ZIP_SIGNATURE):
        raise ReportError("This file is named .docx but its content is not a Word document.")
    return "docx"


def _extract_pdf(data: bytes) -> tuple[str, int]:
    """Return (text, page_count) for a PDF. Encrypted PDFs are rejected, never decrypted."""
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ReportError("This PDF is password-protected. HealthAI does not open protected files.")
        page_count = len(reader.pages)
        if page_count > MAX_PDF_PAGES:
            raise ReportError(
                f"This PDF has {page_count} pages, which is above the {MAX_PDF_PAGES}-page limit."
            )
        page_texts = [page.extract_text() or "" for page in reader.pages]
    except ReportError:
        raise
    except Exception as error:
        # PDF parsers raise many different error types on damaged or hostile files.
        # We never hide the failure: it becomes one clear message, and the original
        # error stays attached as the cause (visible in logs and tracebacks).
        raise ReportError(
            "This PDF could not be read. It may be damaged or use an unsupported format."
        ) from error
    return "\n\n".join(page_texts), page_count


def _check_docx_container(data: bytes) -> None:
    """Make sure the ZIP really is a Word document and is not absurdly large when unpacked.

    This is a basic safeguard against decompression bombs, not a guarantee.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if "word/document.xml" not in {entry.filename for entry in entries}:
                raise ReportError("This file is not a valid Word document.")
            if sum(entry.file_size for entry in entries) > MAX_UNCOMPRESSED_BYTES:
                raise ReportError("The Word file is too large once unpacked.")
    except zipfile.BadZipFile as error:
        raise ReportError("This Word file is damaged and could not be opened.") from error


def _extract_docx(data: bytes) -> tuple[str, None]:
    """Return (text, None) for a DOCX, keeping paragraphs and tables in document order."""
    _check_docx_container(data)
    try:
        document = Document(io.BytesIO(data))
        lines: list[str] = []
        for block in document.iter_inner_content():
            if isinstance(block, Paragraph):
                lines.append(block.text)
            elif isinstance(block, Table):
                for row in block.rows:
                    lines.append(" | ".join(cell.text.strip() for cell in row.cells))
    except Exception as error:
        # Same reasoning as for PDFs: one clear message, original error kept as the cause.
        raise ReportError("This Word file could not be read. It may be damaged.") from error
    return "\n".join(lines), None


def _normalise(text: str) -> str:
    """Remove control characters and collapse runs of blank lines."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_CHARS.sub("", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract_text(filename, data: bytes, max_bytes: int | None = None) -> ExtractionResult:
    """Validate an uploaded file and extract its text.

    Raises ReportError for anything that cannot be accepted or read, including
    files that contain no text at all.
    """
    display_name = clean_display_name(filename)
    file_type = validate_upload(filename, data, max_bytes)
    if file_type == "pdf":
        raw_text, page_count = _extract_pdf(data)
    else:
        raw_text, page_count = _extract_docx(data)

    text = _normalise(raw_text)
    if not text:
        raise ReportError(NO_TEXT_MESSAGE)
    truncated = len(text) > MAX_EXTRACTED_CHARS
    if truncated:
        text = text[:MAX_EXTRACTED_CHARS]
    return ExtractionResult(
        file_name=display_name,
        file_type=file_type,
        text=text,
        page_count=page_count,
        character_count=len(text),
        truncated=truncated,
    )