"""Smoke tests that confirm the project skeleton is intact."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Current Streamlit releases declare Python 3.11 as their minimum.
MINIMUM_PYTHON = (3, 11)

REQUIRED_FOLDERS = ["pages", "database", "services", "utils", "data", "tests", "docs"]
REQUIRED_FILES = [
    "app.py",
    "requirements.txt",
    "requirements-dev.txt",
    "README.md",
    ".gitignore",
    ".env.example",
    "pytest.ini",
    ".streamlit/config.toml",
    "database/__init__.py",
    "services/__init__.py",
    "utils/__init__.py",
]

# Rules that must stay in .gitignore so secrets and personal data are never
# committed. "!.env.example" keeps the empty configuration template trackable.
REQUIRED_GITIGNORE_RULES = [".env", "*.db", "*.sqlite3", "!.env.example"]


def read_env_example() -> str:
    """Return the text of .env.example (fails the test if the file is missing)."""
    return (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")


def read_gitignore_rules() -> list[str]:
    """Return the active rules in .gitignore, skipping blank lines and comments."""
    text = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    rules = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            rules.append(stripped)
    return rules


def test_python_version_is_supported():
    """The interpreter running the tests must meet the minimum version."""
    assert sys.version_info >= MINIMUM_PYTHON, (
        f"Python {sys.version.split()[0]} is older than required {MINIMUM_PYTHON}"
    )


def test_required_folders_exist():
    """Every approved folder must exist."""
    missing = [name for name in REQUIRED_FOLDERS if not (PROJECT_ROOT / name).is_dir()]
    assert not missing, f"Missing folders: {missing}"


def test_required_files_exist():
    """Every initial project file must exist."""
    missing = [name for name in REQUIRED_FILES if not (PROJECT_ROOT / name).is_file()]
    assert not missing, f"Missing files: {missing}"


def test_env_example_defaults_to_fallback_provider():
    """The template must default to the offline fallback AI provider."""
    assert "AI_PROVIDER=fallback" in read_env_example().splitlines()


def test_env_example_contains_no_secret_values():
    """The committed template must never hold a real API key."""
    key_lines = [
        line.strip()
        for line in read_env_example().splitlines()
        if line.strip().startswith("GEMINI_API_KEY=")
    ]
    assert key_lines, "GEMINI_API_KEY entry is missing from .env.example"
    assert all(line == "GEMINI_API_KEY=" for line in key_lines), (
        "GEMINI_API_KEY in .env.example must be empty"
    )


def test_gitignore_protects_env_and_database_files():
    """.gitignore must exclude .env and database files but keep .env.example trackable."""
    rules = read_gitignore_rules()
    missing = [rule for rule in REQUIRED_GITIGNORE_RULES if rule not in rules]
    assert not missing, f"Missing .gitignore rules: {missing}"