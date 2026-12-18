import bcrypt
from datetime import datetime, timedelta
import streamlit as st
from sqlalchemy import select, func
from database import get_db
from models import User, LoginAttempt
from modules.audit_logger import log_action

SESSION_USER_KEY = "auth_user"
_MAX_FAILED_LOGINS = 5
_LOCK_MINUTES = 5
_COMMON_PASSWORDS = {"password", "password1", "12345678", "123456789", "qwerty123", "admin123", "letmein123"}


def hash_password(password: str) -> str:
    if not isinstance(password, str) or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password) > 128:
        raise ValueError("Password is too long.")
    if password.lower() in _COMMON_PASSWORDS:
        raise ValueError("This password is too common. Choose a different one.")
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False



def authenticate(email: str, password: str):
    """Authenticate with DB-backed failed-login throttling and audit logging.

    Failed attempts are stored per email (never the password) and lock the account
    temporarily after 5 attempts. The message stays generic so accounts cannot be
    enumerated.
    """
    email = (email or "").strip().lower()
    now = datetime.utcnow()

    with get_db() as db:
        attempt = db.execute(
            select(LoginAttempt).where(LoginAttempt.email == email)
        ).scalar_one_or_none()

        if attempt and attempt.locked_until and attempt.locked_until > now:
            minutes = max(1, int((attempt.locked_until - now).total_seconds() // 60) + 1)
            return None, f"Too many failed attempts. Try again in {minutes} minute(s)."

        user = db.execute(select(User).where(func.lower(User.email) == email)).scalar_one_or_none()
        inactive = bool(user and not user.is_active)
        bad_password = not user or not verify_password(password or "", user.password_hash)

        if inactive or bad_password:
            if attempt is None:
                attempt = LoginAttempt(email=email, failed_count=0)
                db.add(attempt)
            attempt.failed_count = (attempt.failed_count or 0) + 1
            attempt.last_failed_at = now
            if attempt.failed_count == 1:
                attempt.first_failed_at = now
            if attempt.failed_count >= _MAX_FAILED_LOGINS:
                attempt.locked_until = now + timedelta(minutes=_LOCK_MINUTES)
                attempt.failed_count = 0
            log_action(
                db,
                user_id=user.id if user else None,
                action="login_failed",
                entity_type="user",
                entity_id=user.id,
                details="Failed login attempt (email withheld)",
            )
            if inactive:
                return None, "This account is inactive. Contact the administrator."
            if attempt.locked_until and attempt.locked_until > now:
                return None, f"Too many failed attempts. Try again in {_LOCK_MINUTES} minute(s)."
            return None, "Invalid email or password."

        if attempt:
            db.delete(attempt)

        # return plain dict to store in session
        user_data = {
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "role": user.role,
            "department": user.department,
            "designation": user.designation,
        }
        log_action(db, user_id=user.id, action="login", entity_type="user", entity_id=user.id, details="User logged in")
        return user_data, None

def login_user(user_data: dict):
    st.session_state[SESSION_USER_KEY] = user_data

def logout_user():
    user = st.session_state.get(SESSION_USER_KEY)
    if user:
        try:
            with get_db() as db:
                log_action(db, user_id=user.get("id"), action="logout", entity_type="user", entity_id=user.get("id"), details="User logged out")
        except Exception:
            pass
    st.session_state.pop(SESSION_USER_KEY, None)
    # clear cached page state keys that shouldn't leak across users
    for k in list(st.session_state.keys()):
        if k.startswith("form_") or k.startswith("edit_") or k.startswith("eval_"):
            st.session_state.pop(k, None)

def get_current_user():
    return st.session_state.get(SESSION_USER_KEY)

def is_authenticated() -> bool:
    return get_current_user() is not None

def require_auth():
    if not is_authenticated():
        st.warning("Please log in to continue.")
        st.stop()

def require_role(*roles):
    require_auth()
    user = get_current_user()
    if user.get("role") not in roles:
        st.error("You do not have permission to access this page.")
        st.stop()
    return user

def has_any_admin() -> bool:
    with get_db() as db:
        count = db.execute(select(func.count()).select_from(User).where(User.role == "Administrator")).scalar() or 0
        return count > 0

def create_initial_admin(full_name: str, email: str, password: str, department: str = None, designation: str = None):
    email = (email or "").strip().lower()
    full_name = (full_name or "").strip()
    if not full_name:
        raise ValueError("Full name is required.")
    if not email or "@" not in email:
        raise ValueError("A valid email is required.")
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    with get_db() as db:
        exists = db.execute(select(User).where(func.lower(User.email) == email)).scalar_one_or_none()
        if exists:
            raise ValueError("A user with this email already exists.")
        # Only allow if no admin exists (first-time setup) - caller should enforce too
        admin_count = db.execute(select(func.count()).select_from(User).where(User.role == "Administrator")).scalar() or 0
        if admin_count > 0:
            raise ValueError("An administrator already exists. Please log in.")
        user = User(
            full_name=full_name,
            email=email,
            password_hash=hash_password(password),
            role="Administrator",
            department=(department or "").strip() or None,
            designation=(designation or "").strip() or None,
            is_active=True,
        )
        db.add(user)
        db.flush()
        log_action(db, user_id=user.id, action="create_initial_admin", entity_type="user", entity_id=user.id, details=f"Initial admin created: {email}")
        return user.id
