# 🩺 HealthAI – Educational Health Assistant

![tests](https://github.com/Thulika95/HealthAI/actions/workflows/tests.yml/badge.svg?branch=main)

A multi-user web app for keeping **fictional** health records and reading general health information,
built with Python, Streamlit, PostgreSQL and the Gemini API.

**Live demo:** `https://healthai-x5nx79vfzj9tphg7xkgrbq.streamlit.app/` (registration needs an invite code)

> **Educational prototype. Use fictional data only.** HealthAI is not a medical device and does not
> diagnose, treat or prescribe. In an emergency, contact your local emergency services.

## Features

| Area | What it does |
|---|---|
| **Accounts** | Invite-only registration, login, logout and account deletion |
| **Dashboard and records** | Add, view, edit and delete your own health records |
| **Analytics** | Filters, statistics and charts; descriptive only |
| **Assistant** | Gemini answers with saved chat history, labelled by source, with built-in fallback |
| **Health guides** | General symptom information and home-care tips |
| **Medical reports** | Fictional samples online; PDF and DOCX text extraction when run locally |
| **Privacy and data** | Download, demo reset and deletion of your own data |

## Engineering highlights

- **Passwords** are hashed with Argon2id; plain-text passwords are never stored.
- **Data isolation in two layers:** every query filters by the signed-in user, and PostgreSQL
  row-level security enforces it for a restricted database role.
- **Safety checks run before any AI call.** Recognised self-harm wording gets a built-in support
  message and is also removed from the history sent to the model.
- **Abuse limits:** AI requests are capped per user and in total.
- **Versioned migrations** with Alembic; SQLite locally, Neon PostgreSQL when deployed.
- **Automated tests** on Windows and Linux, plus a PostgreSQL job, with a dependency audit in CI.

## Architecture

```
app.py -> views/, pages/   Streamlit interface and login gate
              |
          services/        authentication, AI, safety, limits, reports (no Streamlit)
              |
          database/        all data access  ->  SQLite (local) or PostgreSQL (cloud)
```

The AI providers (Gemini, Ollama, built-in content) share one interface.

## Run it locally (Windows PowerShell, Python 3.13)

```powershell
git clone https://github.com/Thulika95/HealthAI.git
cd HealthAI
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Edit `.env`:

| Setting | Purpose |
|---|---|
| `APP_MODE=local` | Enables file upload. Any other value gives cloud demo mode |
| `INVITE_CODE` | Required for registration (at least 20 characters in cloud mode) |
| `AI_PROVIDER` | `fallback` (default), `gemini` or `ollama` |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | For Gemini |
| `DATABASE_URL` | Leave empty to use local SQLite |

```powershell
python -m streamlit run app.py --server.address localhost
```

For deployment, see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Tests

```powershell
python -m pytest -q
```

PostgreSQL tests are skipped unless `TEST_DATABASE_URL` points to a **throwaway** database, because
they delete its tables. No test calls a real AI service.

## Privacy

Records and chat history are stored in the database without app-level encryption, so whoever runs
the app can access them. With Gemini, your questions and recent chat history are sent to Google,
and on the free tier Google may use and review them. Uploaded reports are processed in memory and
not saved. Identifier blocking catches only some obvious patterns.

## Limitations

- Built-in health content has **not been reviewed by a clinician**, and AI answers can be wrong.
- The safety check is keyword-based and can miss unusual wording or misspellings.
- No password reset. Refreshing the browser logs you out.
- Login attempt limits apply per browser session and can be bypassed with new sessions.
- No OCR for scanned documents.

## Screenshots

These show the interface before login was added. All data is fictional.

| Dashboard | Health Assistant |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Health Assistant](docs/screenshots/assistant.png) |

| Health Records | Analytics |
|---|---|
| ![Health Records](docs/screenshots/records.png) | ![Analytics](docs/screenshots/analytics.png) |

*Educational project. Not medical advice.*
