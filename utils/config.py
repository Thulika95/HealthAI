"""Settings shared by pages and services."""

import os


def is_cloud() -> bool:
    """True unless APP_MODE is exactly 'local'. A forgotten setting therefore means the safer mode."""
    return os.getenv("APP_MODE", "").strip().lower() != "local"


def positive_int(name: str, default: int) -> int:
    """Read a whole number above zero; anything else gives the default."""
    value = os.getenv(name, "").strip()
    return int(value) if value.isdecimal() and int(value) > 0 else default
