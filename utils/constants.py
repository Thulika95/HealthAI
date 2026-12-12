"""Shared constants. Changing a value here changes it everywhere."""

RECORD_CATEGORIES = [
    "Vitals",
    "Lab Result",
    "Medication Note",
    "Symptom Diary",
    "Appointment",
    "Exercise",
    "Other",
]

MAX_TITLE_LENGTH = 100
MAX_NOTES_LENGTH = 2000
MAX_MEASUREMENT_NAME_LENGTH = 50
MAX_MEASUREMENT_UNIT_LENGTH = 20
MAX_MEASUREMENT_VALUE = 1_000_000_000
MIN_RECORD_YEAR = 1900