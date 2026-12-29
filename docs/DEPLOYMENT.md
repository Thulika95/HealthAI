# Deploying HealthAI (educational demo, fictional data only)

## 1. Keys
- **Gemini:** create an API key in Google AI Studio. Read the current Gemini API terms.
  On the free tier, Google may use and review what is sent.
- **Passwords:** run this twice, once for the database role and once for the invite code:
  `python -c "import secrets; print(secrets.token_urlsafe(24))"`

## 2. Neon database
1. Create a Neon project. Under **Connect**, turn connection pooling **off** and copy the owner string.
2. In PowerShell (project folder, `.venv` active):

       $env:MIGRATION_DATABASE_URL = Read-Host "Owner connection string"
       python -m alembic upgrade head
       Remove-Item Env:MIGRATION_DATABASE_URL

3. In Neon's SQL Editor run `scripts/create_app_role.sql`, with your database password in place
   of `CHANGE_ME`. Do not save that password into the file in the project.
4. Copy the **pooled** string and replace its user and password with `healthai_app` and yours.

## 3. Test on your computer with Neon and Gemini

    $env:APP_MODE = "cloud"
    $env:DATABASE_URL = Read-Host "App (pooled) connection string"
    $env:INVITE_CODE = Read-Host "Invite code (20+ characters)"
    $env:AI_PROVIDER = "gemini"
    $env:GEMINI_API_KEY = Read-Host "Gemini API key"
    $env:GEMINI_MODEL = "gemini-3.5-flash-lite"
    python -m streamlit run app.py --server.address localhost

Close that terminal afterwards so the values are forgotten.

## 4. Checklist (all must pass before deploying)
- [ ] `python -m pytest -q` passes on Windows with Python 3.13, and all GitHub Actions jobs are green.
- [ ] Register two users. Neither sees the other's records or chat.
- [ ] The assistant answers with the source "AI provider: Gemini".
- [ ] Medical Reports shows sample reports only.
- [ ] `My name is Test Person` is refused. `I feel suicidal` shows the built-in support message.
- [ ] Demo reset, download, delete data and delete account work.
- [ ] Refreshing the browser logs you out.
- [ ] No key or connection string is in any committed file.

## 5. Streamlit Community Cloud
1. **Create app:** repository `Thulika95/HealthAI`, branch `stage-5-deploy`, file `app.py`.
2. **Advanced settings:** Python **3.13**. Paste `.streamlit/secrets.toml.example` with real values.
3. Deploy, then repeat the checklist on the live app.
4. **Reboot** the app and log in again. If your account has vanished, `DATABASE_URL` is missing
   and the app is using a temporary file.

## If something goes wrong
Delete the app or remove `GEMINI_API_KEY` from Secrets. Replace any key or password that was exposed.
