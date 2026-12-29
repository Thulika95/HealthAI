# 🩺 HealthAI – Intelligent Healthcare Assistant

An educational web app for personal health-record keeping and general health information, built with
Python, Streamlit and SQLite. It has a safety-first AI assistant that works with or without an AI model.

> **Medical disclaimer:** HealthAI is for education only. It does not diagnose, treat or prescribe, and
> it is not a substitute for professional medical advice. In an emergency, contact your local emergency
> services immediately.

## Screenshots

| Dashboard | Health Records |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Health Records](docs/screenshots/records.png) |

| Analytics (fictional sample data) | Health Assistant |
|---|---|
| ![Analytics](docs/screenshots/analytics.png) | ![Health Assistant](docs/screenshots/assistant.png) |

| Health Guides | Medical Reports |
|---|---|
| ![Health Guides](docs/screenshots/guides.png) | ![Medical Reports](docs/screenshots/reports.png) |

| Privacy and Data |
|---|
| ![Privacy and Data](docs/screenshots/privacy.png) |

All data in the screenshots is fictional.

## Features

| Module | What it does |
|---|---|
| **Dashboard** | Summary cards, recent records, a category chart and a feature overview |
| **Health Records** | Add, view, edit and delete records (title, category, date, notes, optional measurement) stored in SQLite; deleting needs a confirmation |
| **Health Analytics** | Date and category filters, statistics and Plotly charts from your saved records or clearly labelled fictional sample data; descriptive only, never interprets values |
| **Health Assistant** | Chat with saved history; every answer is labelled as coming from an AI provider or from built-in content |
| **Health Guides** | *Symptom Guide* (general information and warning signs, never a diagnosis) and *Home Care Tips* (general self-care for mild complaints, no medicines or doses) |
| **Medical Reports** | Upload PDF or DOCX, validate type, size and content, extract the text for review; handles empty, corrupted and password-protected files; nothing is stored |
| **Privacy and Data** | See what is stored, read the privacy notes, delete all data after typing a confirmation word |

## Safety design

- **Educational only.** Nothing diagnoses, prescribes or gives doses.
- **Safety checks run in application code**, before any AI model is called. Self-harm phrases get a fixed support message and are never sent to a model. Urgent-symptom phrases show an emergency notice first; in the Health Guides they get no explanation at all.
- **The built-in fallback never guesses.** If no topic matches, it says so.
- **Every answer is labelled** (AI provider, built-in content or built-in safety message) and AI answers carry a disclaimer.
- **Uploaded reports are not saved.** They are processed in memory and the extracted text is shown as raw text, not interpreted.
- **Secrets stay out of Git.** API keys live in `.env`; the database, uploads and `.env` are git-ignored.

## Architecture

```
pages/*.py (Streamlit UI)  ->  services/*.py (logic, no Streamlit)  ->  database/*.py (all SQL)  ->  SQLite
                                      |
                                      +--> optional AI provider (Ollama or Gemini), else built-in content
```

- Pages draw the interface and call services. They contain no SQL.
- Services hold the logic and never import Streamlit, so they are tested without a browser.
- Only the `database/` package contains SQL, and every query is parameterised.
- Providers share one interface, so the AI model can be swapped without touching the rest of the app.

## Project structure

```
HealthAI/
├── app.py                      # dashboard (home page)
├── pages/                      # assistant, records, analytics, reports, guides, privacy
├── services/                   # ai_service, guide_service, analytics_service, report_service
├── database/                   # schema.sql, db.py, chat_db.py, data_admin.py
├── utils/                      # constants, validators, helpers, ui
├── data/                       # sample_data.csv, health_topics.json (database is created here, git-ignored)
├── tests/                      # pytest suite
├── docs/screenshots/           # README images
├── requirements.txt            # runtime dependencies
├── requirements-dev.txt        # adds pytest
└── .env.example                # configuration template (no secrets)
```

## Getting started (Windows PowerShell)

```powershell
git clone https://github.com/Thulika95/HealthAI.git
cd HealthAI
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m streamlit run app.py
```

Developed and tested on Windows 11 with Python 3.13.3. Python 3.11 or newer should work. The app starts
and every feature except the optional AI provider works with no internet and no API key.

## Optional: connect an AI model

The default is built-in content (`AI_PROVIDER=fallback`). To use a model, edit `.env`:

| Provider | Settings | Notes |
|---|---|---|
| **Ollama** (local, free) | `AI_PROVIDER=ollama`, `OLLAMA_HOST=http://localhost:11434`, `OLLAMA_MODEL=granite3.3:2b` | Install Ollama, then `ollama pull granite3.3:2b` (about 1.5 GB). Questions are answered on your computer |
| **Gemini** (online, free tier) | `AI_PROVIDER=gemini`, `GEMINI_API_KEY=...`, `GEMINI_MODEL=<a free-tier model>` | Your questions are sent to Google. Model names and free-tier limits change, so check Google AI Studio |

If a provider is unavailable, HealthAI falls back to built-in content and says why. Never commit your `.env`.

## Running the tests

```powershell
python -m pytest -q
```

236 automated tests covered database CRUD, validation, document extraction, the safety checks, the AI
service with fake providers, and the Streamlit pages. No test calls a real AI service or the network.

## Privacy

**Educational prototype: use fictional data only.** HealthAI is not a medical device and gives no
medical advice, diagnosis or treatment.

Each user signs in and can see only their own records and chat history. Data is stored in SQLite
locally (`data/healthai_v2.db`) or PostgreSQL when deployed, and is not encrypted by the app.
Whoever runs the app can access the database. With an online AI provider, questions are sent to
that provider. Identifier blocking catches only some obvious patterns and is not a guarantee.

| Mode | `APP_MODE` | Medical reports |
|---|---|---|
| Cloud demo (default) | anything except `local` | Built-in fictional samples, no upload |
| Local | `local` | PDF/DOCX upload, processed in memory |

Registration needs `INVITE_CODE`. Back up the old database with `python -m scripts.backup_sqlite`.

## Limitations

- Not a medical device. The built-in topics were written from public health guidance and **have not been
  reviewed by a clinician**.
- The emergency check is keyword-based: it can appear for general questions and can miss unusual wording.
- Small AI models can be wrong. Answers are labelled and carry a disclaimer, but they are not verified.
- No password reset, and refreshing the browser logs you out. No app-level encryption at rest.
- Attempt limits apply per browser session (the host reports no visitor IP), so a determined
  attacker can start new sessions. Use long, unique passwords and a long random invite code.
- No OCR: scanned or image-only documents produce no text. Tables and columns can be extracted out of order.
- Analytics are descriptive only and do not tell you whether a value is healthy.
- Tested only on Windows 11. Not deployed.
- The home page shows as "app" in the sidebar because Streamlit names pages after their files.

## Future work

Login and encrypted storage, clinician-reviewed content, OCR for scanned reports, more languages, deployment.

*Educational project. Not medical advice.*