# Migrations

This project uses SQLAlchemy `create_all()` for initial schema creation and a small safe additive migration hook in `database.py` (`_run_safe_migrations()`).

For production schema evolution, you can adopt Alembic:
1. `alembic init migrations`
2. Configure `alembic.ini` and `env.py` to use `DATABASE_URL` / `models.Base.metadata`
3. Generate revisions with `alembic revision --autogenerate -m "message"`
4. Apply with `alembic upgrade head`

The default SQLite database is created automatically on first run.
