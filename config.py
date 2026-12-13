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

def get_database_url() -> str:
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
    try:
        parsed = urlparse(url)
    except Exception:
        return "DATABASE_URL is not a valid connection string."

    host = (parsed.hostname or "").lower()
    user = unquote(parsed.username or "").lower()
    password = unquote(parsed.password or "").lower()
    dbname = (parsed.path or "").lstrip("/").lower()

    if host in _PLACEHOLDER_HOSTS or not host:
        return (
            f'DATABASE_URL still uses the placeholder host "{host or "none"}". '
            "Replace it with the real host from your Neon/Supabase connection string."
        )
    if user in _PLACEHOLDER_USERS:
        return (
            f'DATABASE_URL still uses the placeholder username "{user}". '
            "Replace it with the real database user."
        )
    if password in _PLACEHOLDER_PASSWORDS or not password:
        return "DATABASE_URL has a placeholder or missing password. Paste the real database password."
    if dbname in _PLACEHOLDER_DBS:
        return (
            f'DATABASE_URL still uses the placeholder database name "{dbname}". '
            "Replace it with the real database name."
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
