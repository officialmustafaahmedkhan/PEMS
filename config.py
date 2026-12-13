import os
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"
DATABASE_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR = BASE_DIR / "database" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
BACKUP_DIR = BASE_DIR / "database" / "backup"
BACKUP_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_DB_PATH = DATABASE_DIR / "evaluation_system.db"

def _get_secret(key: str, default=None):
    # Prefer Streamlit secrets, then env vars, then default.
    try:
        import streamlit as st
        if hasattr(st, "secrets") and key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass
    return os.environ.get(key, default)

def _build_url_from_parts() -> str:
    """Assemble a PostgreSQL URL from separate secrets so special characters in the
    password do not need manual percent-encoding."""
    host = _get_secret("DB_HOST")
    if not host:
        return ""
    from urllib.parse import quote

    user = str(_get_secret("DB_USER", "postgres") or "").strip()
    password = str(_get_secret("DB_PASSWORD", "") or "")
    port = str(_get_secret("DB_PORT", "5432") or "5432").strip()
    name = str(_get_secret("DB_NAME", "postgres") or "postgres").strip().lstrip("/")
    sslmode = _get_secret("DB_SSLMODE", "require")
    query = f"?sslmode={sslmode}" if sslmode else ""
    return (
        f"postgresql+psycopg2://{quote(user, safe='')}:{quote(password, safe='')}"
        f"@{str(host).strip()}:{port}/{name}{query}"
    )


def get_database_url() -> str:
    parts_url = _build_url_from_parts()
    if parts_url:
        return parts_url
    url = _get_secret("DATABASE_URL")
    if url:
        url = str(url).strip()
        # Some providers (e.g. Heroku/Render) hand out "postgres://" URLs.
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        # Pin the driver explicitly: SQLAlchemy 2.1 defaults to psycopg3,
        # while this project installs psycopg2-binary.
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg2://" + url[len("postgresql://"):]
        return url
    return f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"

_PLACEHOLDER_HOSTS = {
    "real_host", "real-host", "host", "your_host", "your-host",
    "db_host", "db-host", "hostname", "example.com", "yourdomain.com",
}
_PLACEHOLDER_USERS = {"user", "username", "your_user", "your_username"}
_PLACEHOLDER_PASSWORDS = {"password", "your_password", "pass", "changeme"}
_PLACEHOLDER_DBS = {"dbname", "db_name", "database", "your_database"}


def database_url_issue(url: str = None) -> str:
    """Return a friendly description of an unusable DATABASE_URL, or None if it looks fine."""
    url = url or get_database_url()
    if url.startswith("sqlite"):
        return None
    if url.count("@") > 1:
        return (
            "The database password contains an unencoded \"@\", which breaks the URL. "
            "Write `@` as `%40` inside DATABASE_URL, or (easier) set "
            "`DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` separately in Secrets."
        )
    try:
        parsed = urlparse(url)
    except Exception:
        return "The database connection string is not a valid URL."

    using_parts = bool(_get_secret("DB_HOST"))
    where = "the DB_* secrets" if using_parts else "DATABASE_URL"

    host = (parsed.hostname or "").lower()
    user = unquote(parsed.username or "").lower()
    password = unquote(parsed.password or "").lower()
    dbname = (parsed.path or "").lstrip("/").lower()

    if host in _PLACEHOLDER_HOSTS or not host:
        return (
            f'{where.capitalize()} still use the placeholder host "{host or "none"}". '
            "Put the real host from your Supabase/Neon dashboard, e.g. "
            "`aws-1-ap-southeast-1.pooler.supabase.com`."
        )
    if user in _PLACEHOLDER_USERS:
        return (
            f'{where.capitalize()} still use the placeholder username "{user}". '
            "Use the real database user, e.g. `postgres.<project-ref>` for Supabase."
        )
    if password in _PLACEHOLDER_PASSWORDS or not password:
        return (
            f'The database password in {where} is placeholder or empty. '
            "Paste the real database password (reset it in the provider dashboard if forgotten)."
        )
    if dbname in _PLACEHOLDER_DBS:
        return (
            f'{where.capitalize()} still use the placeholder database name "{dbname}". '
            "For Supabase use `postgres`."
        )
    return None


APP_NAME = "Academic Project Evaluation Management System"
INSTITUTION_NAME = _get_secret("INSTITUTION_NAME", "Academic Institution")
TOTAL_MARKS = 35

RATING_SCALE = [
    ("Excellent", 100),
    ("Very Good", 80),
    ("Good", 60),
    ("Satisfactory", 40),
    ("Poor", 20),
    ("Not Demonstrated", 0),
]
RATING_PERCENTAGES = {name: pct for name, pct in RATING_SCALE}
RATING_OPTIONS = [name for name, _ in RATING_SCALE]

DEFAULT_CRITERIA = [
    ("Problem Identification & Understanding", "Clarity of problem statement, context, and understanding of requirements.", 5, 1),
    ("Innovation & Creativity", "Originality, novelty, and creative value of the proposed solution.", 5, 2),
    ("Technical Implementation", "Quality of design, coding/implementation, tools, and technical correctness.", 10, 3),
    ("Functionality & Demonstration", "Working features, demo quality, and fulfillment of objectives.", 5, 4),
    ("Methodology & Approach", "Planning, methodology, process, and systematic execution.", 4, 5),
    ("Presentation & Communication", "Clarity of presentation, organization, and communication skills.", 3, 6),
    ("Documentation & Q&A", "Quality of documentation and ability to answer questions.", 3, 7),
]

ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".zip", ".png", ".jpg", ".jpeg"}
MAX_UPLOAD_MB = 15
