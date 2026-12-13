from contextlib import contextmanager
from sqlalchemy import create_engine, event, text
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

def init_db():
    # Import models so metadata is populated
    import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _run_safe_migrations()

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
