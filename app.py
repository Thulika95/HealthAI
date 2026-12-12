"""HealthAI entry point.

Temporary version: a setup self-check page. It confirms that the virtual
environment, dependencies, folders and configuration are working. It is NOT
the real dashboard; that replaces this file later in the MVP.
"""

import os
import sys
from importlib import import_module, metadata
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

# Project root = the folder containing this file. Using an absolute path
# means the app works no matter which directory it is launched from.
PROJECT_ROOT = Path(__file__).resolve().parent

# Load variables from .env if present. Returns False (no error) when absent.
load_dotenv(PROJECT_ROOT / ".env")

REQUIRED_FOLDERS = ["pages", "database", "services", "utils", "data", "tests", "docs"]

# (name used by pip, name used in "import ...")
REQUIRED_PACKAGES = [
    ("streamlit", "streamlit"),
    ("pandas", "pandas"),
    ("plotly", "plotly"),
    ("pypdf", "pypdf"),
    ("python-docx", "docx"),
    ("python-dotenv", "dotenv"),
]


def check_package(distribution_name: str, module_name: str) -> tuple[str, str]:
    """Try to import a package and read its installed version.

    Args:
        distribution_name: Name used by pip (e.g. "python-docx").
        module_name: Name used in Python imports (e.g. "docx").

    Returns:
        (version, status). Status is "OK" or an explanation of the failure.
    """
    try:
        import_module(module_name)
        return metadata.version(distribution_name), "OK"
    except (ImportError, metadata.PackageNotFoundError) as error:
        return "-", f"FAILED: {error}"


def check_folders() -> list[dict]:
    """Return a row for each required folder showing whether it exists."""
    return [
        {"Folder": name, "Status": "OK" if (PROJECT_ROOT / name).is_dir() else "MISSING"}
        for name in REQUIRED_FOLDERS
    ]


def main() -> None:
    """Render the setup self-check page."""
    st.set_page_config(page_title="HealthAI", page_icon="🩺", layout="wide")

    st.title("🩺 HealthAI – Intelligent Healthcare Assistant")
    st.caption("Temporary setup check. The real dashboard replaces this page next.")

    st.warning(
        "**Educational use only.** HealthAI does not diagnose, treat or prescribe "
        "and is not a substitute for professional medical advice. In an emergency, "
        "contact your local emergency services immediately."
    )

    package_rows = []
    for distribution_name, module_name in REQUIRED_PACKAGES:
        version, status = check_package(distribution_name, module_name)
        package_rows.append({"Package": distribution_name, "Version": version, "Status": status})
    folder_rows = check_folders()

    left, middle, right = st.columns(3)
    left.metric("Python", sys.version.split()[0])
    middle.metric("AI provider (from .env)", os.getenv("AI_PROVIDER", "fallback"))
    right.metric("Virtual env active", "Yes" if sys.prefix != sys.base_prefix else "No")

    st.subheader("Installed packages")
    st.dataframe(pd.DataFrame(package_rows), hide_index=True, width="stretch")

    st.subheader("Project folders")
    st.dataframe(pd.DataFrame(folder_rows), hide_index=True, width="stretch")

    problems = [r for r in package_rows if r["Status"] != "OK"] + [
        r for r in folder_rows if r["Status"] != "OK"
    ]
    if problems:
        st.error("Setup problems found. See the tables above.")
    else:
        st.success("Environment checks passed: packages import and folders exist.")


main()