# HealthAI – Project Documentation

**Project:** HealthAI – Intelligent Healthcare Assistant
**Author:** Pavani **Course / institution:** SmartInternz (SmartBridge) virtual internship, Generative AI with IBM
**Technology:** Python, Streamlit, SQLite, Pandas, Plotly (optional AI model: IBM Granite via Ollama)

> HealthAI is an educational application. It does not diagnose, treat or prescribe, and it is not a
> substitute for professional medical advice.

## 1. Introduction and problem statement

People keep health information scattered across paper, photos and PDFs, and often look up health questions on
unreliable sources. HealthAI gives one local place to keep personal health records, see simple trends, read the
text of a report, and get cautious, clearly labelled educational information.

## 2. Objectives

1. Manage personal health records (create, view, update, delete) in a database.
2. Show statistics and charts without interpreting values medically.
3. Offer an educational assistant that works with or without an AI model and always says where an answer came from.
4. Extract text from PDF and DOCX reports without storing them.
5. Protect users: safety checks, input validation, privacy controls and tests.

## 3. Features

| Module | Description |
|---|---|
| Dashboard | Summary cards, recent records, category chart, feature overview |
| Health Records | Add, view, edit, delete (with confirmation); optional measurement per record |
| Health Analytics | Filters by date and category; statistics and Plotly charts from saved records or clearly labelled fictional sample data |
| Health Assistant | Chat with saved history; every answer labelled as AI provider, built-in content or built-in safety message |
| Health Guides | Symptom Guide (general information, warning signs, never a diagnosis) and Home Care Tips (general self-care, no medicines or doses) |
| Medical Reports | Upload PDF or DOCX, validate, extract text for review; nothing is stored |
| Privacy and Data | Shows what is stored, explains privacy, deletes all data after typing a confirmation word |

## 4. Technology stack

| Technology | Version used | Purpose |
|---|---|---|
| Python | 3.13.3 | Language |
| Streamlit | 1.68.0 | Web interface |
| SQLite (`sqlite3`) | built into Python | Database |
| Pandas | 2.3.3 | Data handling |
| Plotly | 6.9.0 | Interactive charts |
| pypdf | 6.21.4 | PDF text extraction |
| python-docx | 1.2.0 | DOCX text extraction |
| python-dotenv | 1.2.4 | Reads settings from `.env` |
| pytest | 9.2.0 | Automated tests |
| Ollama + IBM Granite 3.3 2B | optional | Local AI model |

## 5. Architecture

```
pages/*.py (Streamlit UI)  ->  services/*.py (logic, no Streamlit)  ->  database/*.py (all SQL)  ->  SQLite
                                      |
                                      +--> optional AI provider (Ollama or Gemini), else built-in content
```

- **Pages** (`app.py`, `pages/1_...` to `pages/6_...`) draw the interface and call services. They contain no SQL.
- **Services** (`ai_service`, `guide_service`, `analytics_service`, `report_service`) hold the logic. They never
  import Streamlit, so they can be tested without a browser.
- **Database package** (`db.py`, `chat_db.py`, `data_admin.py`, `schema.sql`) is the only place with SQL.
  Every query uses parameters (no string-built SQL), which prevents SQL injection.
- **Utilities** hold constants, validators, display helpers and shared page setup.

## 6. Database design

SQLite file `data/healthai.db` (created automatically, not committed to Git).

**health_records**

| Column | Type | Notes |
|---|---|---|
| id | INTEGER | Primary key, auto-increment |
| title | TEXT | Required, not blank |
| category | TEXT | Required (Vitals, Lab Result, Medication Note, Symptom Diary, Appointment, Exercise, Other) |
| record_date | TEXT | Required, ISO date YYYY-MM-DD |
| notes | TEXT | Optional |
| measurement_name, measurement_value, measurement_unit | TEXT, REAL, TEXT | Optional measurement |
| created_at, updated_at | TEXT | Set automatically (UTC) |

Indexes on `record_date` and `category`.

**chat_messages**

| Column | Type | Notes |
|---|---|---|
| id | INTEGER | Primary key, auto-increment |
| role | TEXT | `user` or `assistant` |
| content | TEXT | Required, not blank |
| source_kind | TEXT | `ai`, `fallback` or `safety` (assistant messages) |
| source_label | TEXT | Human-readable source |
| created_at | TEXT | Set automatically (UTC) |

The two tables are independent (no foreign keys). Uploaded reports are not stored, so there is no table for them.

## 7. AI integration and safety design

- **Provider interface:** one base class with interchangeable providers: built-in fallback (default, offline),
  Ollama (local, e.g. `granite3.3:2b`) and Gemini (online, optional). The provider is chosen in `.env`.
- **Fallback:** curated topics in `data/health_topics.json`. If nothing matches, the app says it has no information
  instead of guessing. The topics were written from public health guidance and have not been reviewed by a clinician.
- **Safety checks in application code, before any model is called:** self-harm phrases get a fixed support message and
  are never sent to a model; urgent-symptom phrases show an emergency notice (and, in the Health Guides, no explanation).
  The check is keyword based and can give false alarms or miss unusual wording.
- **Labelling:** every answer shows its source; AI answers carry a "may contain mistakes, not medical advice" note.
- **Failure handling:** if a provider is unavailable (wrong key, rate limit, timeout, offline), the app falls back to
  built-in content and explains why.
- **Secrets:** API keys are read from `.env`, which is git-ignored. `.env.example` contains no secrets.

## 8. Security and privacy

- Input validation on every form and on the database layer; file validation for uploads (type, size, content signature,
  page and size limits, encrypted files rejected).
- Uploaded files are processed in memory and never written to disk or the database.
- Data is stored locally without encryption and without a login; anyone who can use the computer account can read it.
- Delete-all removes all rows, restarts id counters and compacts the file; it cannot remove copies elsewhere
  (backups, cloud-synced folders, disk remnants).
- If an online AI provider is connected, questions and recent chat messages are sent to it.

## 9. Testing

**Automated:** 236 pytest tests, all passing at the time of writing. They cover database create/read/update/delete,
validation, SQL-injection text, analytics, document extraction (valid, empty, damaged, fake and encrypted files),
the safety checks, the AI service with fake providers and mocked network errors, the guides, privacy deletion and the
Streamlit pages. No test calls a real AI service or the network.

```
python -m pytest -q
```

**Manual (by the author, Windows 11):** adding, editing and deleting records; analytics with sample data; uploading
valid and invalid sample reports; assistant answers, unknown-topic reply, emergency notice, support message and saved
history; Health Guides in built-in mode; privacy page deletion.

**Live AI provider test:** Not performed at the time of writing. The AI path is covered only by automated tests with fake providers.

## 10. How to run

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m streamlit run app.py
```

## 11. Limitations

Not a medical device; topics not clinician-reviewed; keyword-based emergency check; small AI models can be wrong;
single user with no login or encryption; no OCR (scanned documents give no text); descriptive analytics only;
tested on Windows 11 only; not deployed.

## 12. Future enhancements

Login and encrypted storage, clinician-reviewed content, OCR for scanned reports, more languages, deployment.

## 13. Acknowledgements

The project brief and the IBM Granite model come from the SmartInternz (SmartBridge) virtual internship, Generative AI with IBM. IBM Granite 3.3 2B is supported as an optional local provider through Ollama. The design, code, tests and documentation were developed with the help of an AI assistant (Claude, by Anthropic); the author ran and tested the result on a Windows 11 laptop. The project is built with open-source software: Python, Streamlit, SQLite, pandas, Plotly, pypdf, python-docx, python-dotenv and pytest.

## 14. Screenshots

See the `docs/screenshots` folder and the README. All data shown is fictional.