import os
from pathlib import Path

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
