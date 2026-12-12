from sqlalchemy import select, func
from sqlalchemy.orm import joinedload
from database import get_db
from models import User, EvaluatorAssignment, Project, Evaluation, ProjectStudent
from modules.audit_logger import log_action
from auth import hash_password

def list_evaluators(active_only=False):
    with get_db() as db:
        q = select(User).where(User.role == "Evaluator").order_by(User.full_name.asc())
        if active_only:
            q = q.where(User.is_active == True)
        return db.execute(q).scalars().all()

def list_all_users():
    with get_db() as db:
        return db.execute(select(User).order_by(User.role.asc(), User.full_name.asc())).scalars().all()

def create_evaluator(data: dict, actor_user_id: int):
    with get_db() as db:
        full_name = (data.get("full_name") or "").strip()
        email = (data.get("email") or "").strip().lower()
        password = data.get("password") or ""
        department = (data.get("department") or "").strip() or None
        designation = (data.get("designation") or "").strip() or None
        if not full_name or not email:
            raise ValueError("Full name and email are required.")
        if "@" not in email:
            raise ValueError("A valid email is required.")
        if len(password) < 8:
            raise ValueError("Password must be at least 8 characters.")
        exists = db.execute(select(User).where(func.lower(User.email) == email)).scalar_one_or_none()
        if exists:
            raise ValueError("A user with this email already exists.")
        user = User(full_name=full_name, email=email, password_hash=hash_password(password),
                    role="Evaluator", department=department, designation=designation, is_active=True)
        db.add(user)
        db.flush()
        log_action(db, user_id=actor_user_id, action="create_evaluator", entity_type="user", entity_id=user.id,
                   details=f"Created evaluator {email}")
        return user.id

def update_user(user_id: int, data: dict, actor_user_id: int):
    with get_db() as db:
        user = db.get(User, user_id)
        if not user:
            raise ValueError("User not found.")
        full_name = (data.get("full_name") or "").strip()
        email = (data.get("email") or "").strip().lower()
        department = (data.get("department") or "").strip() or None
        designation = (data.get("designation") or "").strip() or None
        role = (data.get("role") or user.role).strip()
        is_active = bool(data.get("is_active", user.is_active))
        if not full_name or not email:
            raise ValueError("Full name and email are required.")
        if role not in ("Administrator", "Evaluator"):
            raise ValueError("Invalid role.")
        dup = db.execute(select(User).where(func.lower(User.email) == email, User.id != user_id)).scalar_one_or_none()
        if dup:
            raise ValueError("Another user with this email exists.")
        # prevent deactivating last active admin
        if user.role == "Administrator" and (not is_active or role != "Administrator"):
            active_admins = db.execute(select(func.count()).select_from(User).where(User.role == "Administrator", User.is_active == True, User.id != user_id)).scalar() or 0
            if active_admins == 0:
                raise ValueError("Cannot deactivate or demote the last active administrator.")
        user.full_name = full_name
        user.email = email
        user.department = department
        user.designation = designation
        user.role = role
        user.is_active = is_active
        new_password = (data.get("password") or "").strip()
        if new_password:
            if len(new_password) < 8:
                raise ValueError("New password must be at least 8 characters.")
            user.password_hash = hash_password(new_password)
        log_action(db, user_id=actor_user_id, action="update_user", entity_type="user", entity_id=user_id, details=f"Updated user {email}")
        return True

def set_user_active(user_id: int, active: bool, actor_user_id: int):
    with get_db() as db:
        user = db.get(User, user_id)
        if not user:
            raise ValueError("User not found.")
        if user.role == "Administrator" and not active:
            active_admins = db.execute(select(func.count()).select_from(User).where(User.role == "Administrator", User.is_active == True, User.id != user_id)).scalar() or 0
            if active_admins == 0:
                raise ValueError("Cannot deactivate the last active administrator.")
        user.is_active = bool(active)
        log_action(db, user_id=actor_user_id, action="set_user_active", entity_type="user", entity_id=user_id, details=f"active={active}")
        return True

def get_evaluator_assignments(evaluator_id: int):
    with get_db() as db:
        assignments = db.execute(
            select(EvaluatorAssignment)
            .options(
                joinedload(EvaluatorAssignment.project).joinedload(Project.course),
                joinedload(EvaluatorAssignment.project).joinedload(Project.student_links).joinedload(ProjectStudent.student),
            )
            .where(EvaluatorAssignment.evaluator_id == evaluator_id)
            .order_by(EvaluatorAssignment.assigned_at.desc())
        ).unique().scalars().all()
        return assignments

def get_evaluator_completion_stats(evaluator_id: int):
    with get_db() as db:
        assigned = db.execute(select(func.count()).select_from(EvaluatorAssignment).where(EvaluatorAssignment.evaluator_id == evaluator_id)).scalar() or 0
        submitted = db.execute(select(func.count()).select_from(Evaluation).where(Evaluation.evaluator_id == evaluator_id, Evaluation.status == "Submitted")).scalar() or 0
        drafts = db.execute(select(func.count()).select_from(Evaluation).where(Evaluation.evaluator_id == evaluator_id, Evaluation.status == "Draft")).scalar() or 0
        # pending = assigned projects with no submitted evaluation
        submitted_project_ids = select(Evaluation.project_id).where(Evaluation.evaluator_id == evaluator_id, Evaluation.status == "Submitted")
        pending = db.execute(select(func.count()).select_from(EvaluatorAssignment).where(
            EvaluatorAssignment.evaluator_id == evaluator_id,
            ~EvaluatorAssignment.project_id.in_(submitted_project_ids)
        )).scalar() or 0
        return {"assigned": assigned, "submitted": submitted, "drafts": drafts, "pending": pending}
