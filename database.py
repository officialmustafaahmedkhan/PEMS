from contextlib import contextmanager
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, declarative_base, scoped_session
from config import get_database_url

DATABASE_URL = get_database_url()

engine_kwargs = {"pool_pre_ping": True, "future": True}
if DATABASE_URL.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(DATABASE_URL, **engine_kwargs)

# Enforce SQLite foreign keys
if DATABASE_URL.startswith("sqlite"):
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
    """Apply safe additive migrations for existing databases."""
    if not DATABASE_URL.startswith("sqlite"):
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
