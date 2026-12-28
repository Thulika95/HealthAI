"""Catch OBVIOUS identifiers before text is saved or sent.

This is a safety net, not a guarantee: it cannot recognise most names, addresses or health
details, and it cannot tell whether text is fictional.
"""

import re

PATTERNS = {
    "an email address": r"[\w.+-]+@[\w-]+\.[\w.-]+",
    "a phone number": r"(?<!\d)(?:\+\d{1,3}[\s-]?)?(?:\d{5}[\s-]?\d{5}|\d{3}[\s-]\d{3}[\s-]\d{4})(?!\d)",
    "a 12-digit ID number": r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)",
    "a PAN number": r"\b[A-Z]{5}\d{4}[A-Z]\b",
    "a date of birth": r"(?i)\b(?:date of birth|d\.?o\.?b\b\.?)[^\n]{0,12}\d",
    "a name": r"(?i)\bmy (?:full )?name is\b",
    "a patient or ID number": r"(?i)\b(?:mrn|uhid|aadhaar|patient id)\b[\s:#.-]*(?=[a-z-]*\d)[a-z0-9-]{4,}",
}


def find_identifiers(*texts) -> list[str]:
    """Return what kinds of identifier appear in any of the texts."""
    joined = "\n".join(str(text) for text in texts if text)
    return [label for label, pattern in PATTERNS.items() if re.search(pattern, joined)]


def refusal_message(found: list[str]) -> str:
    return (
        f"Not saved or sent: this looks like it contains {', '.join(found)}. "
        "Use fictional data only and remove identifying details."
    )
