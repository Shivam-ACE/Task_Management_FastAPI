# Taskboard

A personal task manager with a FastAPI backend and a browser dashboard. FastAPI serves the dashboard and API from the same origin, so no separate frontend build is required.

- Create, edit, complete, reopen, delete, search, and filter your tasks.
- Organize tasks into named projects, or leave them unassigned. Deleting a project keeps its tasks.
- Sign in with a username or email and password, or with Google.
- Use account settings to link Google or add a Taskboard password to a Google account.
- Request a single-use password reset link by email.

## Local setup

Use Python 3.13 or 3.14. Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

On macOS or Linux, activate with `source .venv/bin/activate`. If `.env` does not exist, create it with `cp .env.example .env`.

Set `SECRET_KEY` to a generated value:

```sh
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Then install dependencies, apply migrations, and start the app:

```sh
python -m pip install -r requirements.txt
python -m alembic upgrade head
python -m uvicorn main:app --reload
```

Open [Taskboard](http://localhost:8000) or [Swagger UI](http://localhost:8000/docs). The example uses a local SQLite database. To use PostgreSQL, set `DB_CONNECTION` to its connection URL before running the migration.

## Configuration

| Variable | Purpose |
| --- | --- |
| `DB_CONNECTION` | Database connection URL. Use PostgreSQL for hosted deployments. |
| `SECRET_KEY`, `ALGORITHM` | JWT signing configuration. Use a unique secret and keep `HS256` unless you have a reason to change it. |
| `EXP_TIME` | Browser session and bearer-token lifetime, in minutes. |
| `SESSION_COOKIE_SECURE` | `false` for local HTTP, `true` for deployed HTTPS. |
| `GOOGLE_CLIENT_ID` | Optional Google OAuth **Web application** client ID. |
| `APP_BASE_URL` | Public origin used in password reset links, such as `http://localhost:8000` or your deployed HTTPS URL. |
| `MAIL_USERNAME`, `MAIL_PASSWORD` | Optional Gmail address and app password for welcome and password reset emails. |
| `REDIS_URL` | Optional Redis connection URL to share login rate limits across workers. With no Redis URL, limits are per process. |

Keep `.env` out of version control. Restart FastAPI after changing local environment settings.

### Google sign-in

1. In [Google Cloud → OAuth Clients](https://console.cloud.google.com/auth/clients), create a **Web application** client.
2. Add `http://localhost` and `http://localhost:8000` to **Authorized JavaScript origins** for local use. Add your exact HTTPS origin for production. `127.0.0.1` is a separate origin and must be registered separately if used. The popup flow does not require a redirect URI.
3. Set `GOOGLE_CLIENT_ID` to that client ID. If the OAuth app is in testing mode, add your Google account as a test user.

New Google users choose a Taskboard username. To add password sign-in, open **Account settings → Set a password**, then confirm with the same Google account. If you already have a password account with that email, log in with it and link Google in **Account settings**.

### Password reset

Configure Gmail app-password credentials and `APP_BASE_URL`, then use **Forgot password?** on the login screen. Reset links expire after 30 minutes and can be used once. A successful reset revokes the account’s existing browser sessions and API tokens. Google-only accounts can first add a password in **Account settings**.

## API and tests

- `/docs` — interactive API documentation
- `/health` — service health endpoint
- `/projects` — list and create personal projects; rename or delete by ID. Task create and update requests accept `project_id`; send `null` to unassign a task.
- `POST /users/login` — returns a JWT. Send it as `Authorization: Bearer <token>` on authenticated API calls.

Run the test suite with:

```sh
python -m unittest discover -s tests -v
```

The suite uses temporary databases and mocks Google verification and outgoing reset email.

## Deployment

Run `python -m alembic upgrade head` before serving a new release. The migrations support both empty databases and existing Taskboard databases; an older task with no owner stays unassigned.

On Render, the dashboard and API can run as a single Python web service backed by PostgreSQL. Use `/health` for the health check. Render’s free web services block Gmail’s SMTP port (`587`), so email on the free tier requires an HTTPS email provider integration. The current Gmail SMTP integration can use a paid web service.

### Move to Vercel

1. Import the GitHub repository at [vercel.com/new](https://vercel.com/new), or run `npx vercel@latest login` and `npx vercel@latest link` from the repository. Use the repository root and the FastAPI preset. `main.py` is the entrypoint; no Dockerfile, start command, or `PORT` setting is needed on Vercel.
2. Set the Production environment variables in Vercel. Reuse the existing **pooled Neon URL** as `DB_CONNECTION` to keep users and tasks. Set `SECRET_KEY`, `ALGORITHM`, `EXP_TIME`, and `SESSION_COOKIE_SECURE=true`. Add `GOOGLE_CLIENT_ID`, the Redis TCP URL, and mail settings if used. Set `APP_BASE_URL` to the final HTTPS origin if password reset email is configured. Use separate credentials and a separate Neon branch when testing preview deployments.
3. Apply `python -m alembic upgrade head` once against the **direct Neon URL** (use it as `DB_CONNECTION` only for the migration command). Run this before promoting the Vercel deployment. Imports, requests, and preview builds do not run migrations.
4. Add the final Vercel origin to **Authorized JavaScript origins** in Google Cloud, then verify `/health`, login, projects, and task assignment on Vercel. Verify reset email if configured. Keep Render available until those checks pass.
