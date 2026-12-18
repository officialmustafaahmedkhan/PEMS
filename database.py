from contextlib import contextmanager
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base, scoped_session
from config import get_database_url

DATABASE_URL = get_database_url()
IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine_kwargs = {"pool_pre_ping": True, "future": True}
if IS_SQLITE:
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    # Recycle connections so long-running cloud apps do not use stale ones.
    engine_kwargs["pool_recycle"] = 300

engine = create_engine(DATABASE_URL, **engine_kwargs)

# Enforce SQLite foreign keys
if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

SessionLocal = scoped_session(sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True, expire_on_commit=False))
Base = declarative_base()

@contextmanager
def get_db():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

SCHEMA_LOCK_KEY = 987654321


def init_db():
    try:
        _ensure_schema()
        _run_safe_migrations()
    except Exception as exc:  # pragma: no cover - depends on external database
        _report_db_failure(exc)


def _ensure_schema():
    """Create missing tables, tolerating two app instances starting at the same time."""
    import models  # noqa: F401

    if IS_SQLITE:
        _create_all_tolerant()
        return
    # PostgreSQL: serialize schema creation across containers/reruns with an advisory lock.
    with engine.connect() as lock_conn:
        # Fail fast instead of hanging forever if another instance holds the lock.
        lock_conn.execute(text("SET LOCAL statement_timeout = '45s'"))
        lock_conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": SCHEMA_LOCK_KEY})
        try:
            _create_all_tolerant()
        finally:
            lock_conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": SCHEMA_LOCK_KEY})
            lock_conn.commit()


def _create_all_tolerant(retries: int = 3):
    """Run create_all; ignore "already exists" races and retry with a fresh transaction."""
    last_error = None
    for _ in range(retries):
        try:
            Base.metadata.create_all(bind=engine)
            return
        except Exception as exc:
            message = str(getattr(exc, "orig", exc)).lower()
            racing = (
                "already exists" in message
                or "duplicate key" in message
                or "duplicate_table" in message
            )
            if not racing:
                raise
            last_error = exc

    # If the schema really is complete now, a racing error is harmless.
    inspector = inspect(engine)
    missing = [
        table.name
        for table in Base.metadata.sorted_tables
        if not inspector.has_table(table.name)
    ]
    if missing:
        raise last_error


def _report_db_failure(exc):
    """Show an actionable message instead of a raw traceback when the database is unusable."""
    from config import database_url_issue

    import re

    issue = database_url_issue()
    raw = str(getattr(exc, "orig", exc)).strip().splitlines()[0][:300]
    # Never echo credentials if a driver includes the DSN in its error text.
    raw = re.sub(r"(?i)(password\s*=\s*)[^\s;]+", r"\1****", raw)
    raw = re.sub(r"://[^:/@\s]+:[^@/\s]+@", "://****:****@", raw)
    lowered = raw.lower()
    connection_problem = issue is not None or any(
        marker in lowered
        for marker in (
            "could not translate",
            "password authentication",
            "no tenant",
            "connection refused",
            "connect",
            "timeout",
            "ssl",
            "terminating connection",
            "server closed",
            "role",
        )
    )

    lines = []
    if connection_problem:
        lines.append(
            f"**{issue}**"
            if issue
            else "The app could not connect to the database configured in your secrets."
        )
        lines.append(f"\nDetails: `{raw}`")
        lines.append(
            "\n**How to fix**\n"
            "1. Open Streamlit Cloud -> your app -> **Settings** -> **Secrets**.\n"
            "2. Either paste a full URL:\n"
            "   `DATABASE_URL = \"postgresql://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require\"`\n"
            "   (URL-encode special characters in the password: `@` -> `%40`, `#` -> `%23`), **or**\n"
            "   use separate keys so no encoding is needed:\n"
            "   `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `DB_PORT`.\n"
            "3. Leave the database settings out entirely to fall back to local SQLite "
            "(data on Streamlit Cloud will be lost on restart).\n"
            "4. **Save**, then **Reboot** the app."
        )
        title = "Database connection failed"
    else:
        lines.append(
            "The database is reachable, but preparing the tables failed. This usually means two "
            "app instances started at the same time, or a previous attempt stopped halfway."
        )
        lines.append(f"\nDetails: `{raw}`")
        lines.append(
            "\n**What to do**\n"
            "1. Reboot the app (or press **R**). It will retry automatically.\n"
            "2. If the same error returns, open **Manage app -> Logs** and share that line."
        )
        title = "Database setup error"

    message = "\n".join(lines)
    try:
        import streamlit as st

        st.set_page_config(page_title="PEMS - Database error", page_icon="⚠️")
        st.error(title)
        st.markdown(message)
        st.info("When the problem is fixed, press **R** or reboot the app to retry.")
        st.stop()
    except ImportError:
        pass
    raise RuntimeError(message) from exc

def _run_safe_migrations():
    """Apply safe additive migrations for existing SQLite databases."""
    if not IS_SQLITE:
        return
    with engine.begin() as conn:
        # Ensure audit_logs has details column (example of safe migration pattern)
        cols = conn.execute(text("PRAGMA table_info(audit_logs)")).fetchall()
        if cols:
            col_names = {c[1] for c in cols}
            if "details" not in col_names:
                conn.execute(text("ALTER TABLE audit_logs ADD COLUMN details TEXT"))
        # Ensure evaluations has updated_at
        cols = conn.execute(text("PRAGMA table_info(evaluations)")).fetchall()
        if cols:
            col_names = {c[1] for c in cols}
            if "updated_at" not in col_names:
                conn.execute(text("ALTER TABLE evaluations ADD COLUMN updated_at DATETIME"))

    # Migrate evaluations to support per-student (individual member) evaluation.
    with engine.connect() as conn:
        cols = conn.execute(text("PRAGMA table_info(evaluations)")).fetchall()
        col_names = {c[1] for c in cols} if cols else set()
    if cols and "student_id" not in col_names:
        with engine.begin() as conn:
            conn.execute(text("PRAGMA foreign_keys=OFF"))
            conn.execute(text("ALTER TABLE evaluations RENAME TO evaluations_old"))
            conn.execute(text("""
                CREATE TABLE evaluations (
                    id INTEGER PRIMARY KEY,
                    project_id INTEGER NOT NULL,
                    evaluator_id INTEGER NOT NULL,
                    student_id INTEGER,
                    total_score FLOAT NOT NULL DEFAULT 0,
                    overall_comments TEXT,
                    strengths TEXT,
                    areas_for_improvement TEXT,
                    recommendations TEXT,
                    status VARCHAR(20) NOT NULL DEFAULT 'Draft',
                    submitted_at DATETIME,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
                    FOREIGN KEY(evaluator_id) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE,
                    CONSTRAINT uq_project_evaluator_student_eval UNIQUE (project_id, evaluator_id, student_id)
                )
            """))
            conn.execute(text("""
                INSERT INTO evaluations (id, project_id, evaluator_id, student_id, total_score, overall_comments, strengths, areas_for_improvement, recommendations, status, submitted_at, created_at, updated_at)
                SELECT id, project_id, evaluator_id, NULL, total_score, overall_comments, strengths, areas_for_improvement, recommendations, status, submitted_at, created_at, updated_at
                FROM evaluations_old
            """))
            conn.execute(text("DROP TABLE evaluations_old"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_evaluations_project_id ON evaluations(project_id)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_evaluations_evaluator_id ON evaluations(evaluator_id)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_evaluations_student_id ON evaluations(student_id)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_eval_project_status ON evaluations(project_id, status)"))
            conn.execute(text("PRAGMA foreign_keys=ON"))
