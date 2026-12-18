# Security & Data Protection

This page describes what the app does to protect the database and what you must still do
when deploying it.

## Built into the app

| Area | Protection |
| --- | --- |
| Passwords | bcrypt (cost 12), never stored in plain text, never echoed in errors or audit logs |
| Login abuse | 5 failed attempts per email -> 5-minute lockout, stored in the DB (`login_attempts`) and logged as `login_failed` |
| Authorization | Administrator vs Evaluator page guards; evaluators only see assigned projects |
| SQL injection | All application queries use SQLAlchemy ORM / bound parameters; no user input is concatenated into SQL |
| Secrets | Loaded from Streamlit Secrets or environment variables; no real credentials in source; masked on the Settings page |
| Transport | PostgreSQL URLs default to `?sslmode=require`; use `DB_SSLMODE` to override only if your provider requires it |
| Error messages | Credentials are redacted; infrastructure details are limited to what is needed to fix configuration |
| Uploads | Extension allowlist, 15 MB cap, magic-byte content check, randomized storage keys (no server paths in the DB), cleanup on replace/delete |
| Audit trail | Logins, failed logins, mutations, imports, backup creation and backup downloads |
| Backup safety | Backup download is admin-only and audited; UI warns that backups contain password hashes |

## What you must do when deploying

1. **Use a unique, strong database password.** Never reuse a password from another service and
   never paste real credentials in chat, tickets or screenshots. If a password was ever shared,
   rotate it: Supabase → Project Settings → Database → **Reset database password**.
2. **Prefer separate secret keys** over one URL when the password contains special characters:
   `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `DB_PORT`. The app encodes them safely.
3. **Use a dedicated database role** with only the privileges the app needs
   (`SELECT`, `INSERT`, `UPDATE`, `DELETE`, and `CREATE` for first-run table setup). Do not use a
   personal superuser account. Keep `sslmode=require`.
4. **Create the admin account once** on the live database and use a strong, unique password.
   Do not leave a test admin account active.
5. **Rotate credentials periodically** and after anyone with access leaves.
6. **Treat backups as sensitive**: they contain password hashes and all evaluation data. Store
   encrypted, restrict access, and delete old copies. For PostgreSQL use the provider's
   backup/snapshot tooling instead of file backups.
7. **Delete test data** before going live; audit logs and imported students/projects remain in
   the database.
8. **Keep Streamlit secrets private.** `.streamlit/secrets.toml` is git-ignored; only commit the
   `.example` template.

## Known limits

- Streamlit Community Cloud has an ephemeral filesystem: uploaded documents and SQLite file
  backups do not survive restarts. The PostgreSQL data itself is persistent.
- Authentication is session-based with no MFA. Add SSO/MFA at the proxy layer if your institution
  requires it.
- Row-level database authorization is not used; authorization is enforced in the application
  services and pages. Do not expose the database directly to users.
- Audit logs are ordinary database rows. Protect database credentials so they cannot be edited.

## Reporting a security issue

Contact the repository owner privately rather than opening a public issue with exploit details.
