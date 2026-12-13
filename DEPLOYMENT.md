# Deployment Guide (Live / Streamlit Community Cloud)

This project runs locally with **SQLite** out of the box (no setup needed).

For a **live** deployment where data must survive, read the section below.

---

## Why data disappears on Streamlit Community Cloud

Streamlit Community Cloud runs each app in a container whose filesystem is **ephemeral**:

- When the app **sleeps**, **restarts**, or is **redeployed**, the container is replaced.
- `database/evaluation_system.db` (SQLite) is recreated empty, so the admin account and all
  courses/students/projects/evaluations are gone.

This is not a bug in the app — it is how Community Cloud storage works. SQLite cannot be made
persistent on that platform.

## Recommended fix: use a free PostgreSQL database

The app supports any SQLAlchemy `DATABASE_URL`. When it is set, the app uses PostgreSQL instead
of the local SQLite file.

### 1. Create a free PostgreSQL database

Use either service (both have free tiers):

- **Neon** — https://neon.tech
- **Supabase** — https://supabase.com

Create a project/database and copy the connection string. It looks like:

```
postgresql://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require
```

> If the provider gives you a `postgres://...` URL, that is fine — the app converts it to
> `postgresql://...` automatically. If your password contains special characters (`@`, `#`, `%`,
> etc.), URL-encode them in the connection string.

### 2. Add it to Streamlit Cloud secrets

1. Open https://share.streamlit.io
2. Select the app → **⋮ menu → Settings → Secrets**
3. Paste:

```toml
DATABASE_URL = "postgresql://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require"
INSTITUTION_NAME = "Your Institution Name"
```

4. **Save**, then **Reboot app**.

> **Simpler: skip URL encoding entirely.** Instead of one long URL, you can put the parts in
> Secrets and the app will assemble them safely (recommended when the password contains
> `@`, `#`, `!`, `%`):
>
> ```toml
> DB_HOST = "aws-1-ap-southeast-1.pooler.supabase.com"
> DB_USER = "postgres.abcdefghijklm"
> DB_PASSWORD = "your real password, special characters allowed"
> DB_NAME = "postgres"
> DB_PORT = "5432"
> ```
>
> If `DB_HOST` is set it takes priority over `DATABASE_URL`.

### Supabase specifics

- Use the **Session pooler** host `aws-1-<region>.pooler.supabase.com` (or `aws-0-...`).
  The direct host `db.<project-ref>.supabase.co` is **IPv6-only** and will not work from
  Streamlit Cloud.
- Username must include the project ref: `postgres.<project-ref>`. Plain `postgres` gives
  `no tenant identifier provided`.
- Database name is `postgres`.
- Forgot the password? Supabase → **Project Settings → Database → Reset database password**.
  Resetting does not delete data.


### 3. First launch

On the first launch against the new database, the app shows **First-Time Administrator Setup**.
Create the admin account once — it is now stored in PostgreSQL and will survive restarts and
redeploys.

Verify in the app: **Settings / Audit → Backup & System Info** shows
**Database backend: PostgreSQL (external, persistent)**.

> The app creates its tables automatically on first connection. No manual SQL is required.

---

## Alternative: host on a server with a persistent disk

If you prefer to keep SQLite, run the app on a VPS (or any machine with a persistent disk) and
keep `database/evaluation_system.db` on that disk. Do **not** deploy SQLite to Community Cloud
if the data must persist.

---

## Troubleshooting: "Database connection failed"

The app now detects the most common secrets mistakes and shows a readable error page instead of a
raw traceback.

| Message | Cause | Fix |
| --- | --- | --- |
| `placeholder host "REAL_HOST"` | You pasted the example line without editing it | Replace `USER`, `PASSWORD`, `HOST`, `DBNAME` with real values |
| `placeholder username` / `placeholder password` | Secrets still contain `USER` / `PASSWORD` | Paste the real credentials from your DB provider |
| `could not translate host name` | Host is wrong, or a copy-paste added spaces/newline | Re-copy the host from the provider dashboard |
| `password authentication failed` | Wrong password, or `@` not URL-encoded (`%40`) | Re-copy the password and encode special characters |
| `SSL connection is required` | Missing `?sslmode=require` on Neon/Supabase | Append `?sslmode=require` to the URL |
| `table "users" already exists` | Two instances started at once (common during redeploy) | App now retries automatically; if it repeats, just reboot again |

After editing secrets, always **Save** and **Reboot** the app. To confirm the backend, open
**Settings / Audit** — it should say **PostgreSQL (external, persistent)**.

If the error page is not visible, check **Manage app → Logs** in Streamlit Cloud for the same
message.

---

## Private GitHub repository

If the GitHub repo is private, Streamlit Cloud must be authorized to read it:

1. https://share.streamlit.io → app → **Settings**
2. Check **Repository** = `officialmustafaahmedkhan/PEMS`, **Branch** = `main`,
   **Main file path** = `app.py`
3. Reconnect GitHub and grant access to the private repository
4. **Reboot app**

Pushing to GitHub only updates the live app if it is connected to this repo/branch. Otherwise
use **Redeploy**.

---

## Other live limitations

- **Uploaded project documents** (`database/uploads/`) are also stored on the ephemeral disk and
  are lost on restart. For production, store documents in external object storage or a database.
- **App backups** created from Settings are written to the ephemeral disk. With PostgreSQL, use
  your provider's backup/snapshot feature instead.
- **Secrets** must be set in the Streamlit Cloud UI or in `.streamlit/secrets.toml` for local runs.
  Never commit real secrets — `.streamlit/secrets.toml` is git-ignored.

---

## Quick checklist for a working live app

- [ ] GitHub repo accessible to Streamlit Cloud (public, or authorized private repo)
- [ ] Main file path = `app.py`, branch = `main`
- [ ] `DATABASE_URL` (PostgreSQL) set in Streamlit secrets
- [ ] App rebooted after changing secrets
- [ ] Settings page shows "PostgreSQL (external, persistent)"
- [ ] Admin account created once on the new database
