from datetime import datetime
from sqlalchemy import select, func
from database import get_db
from models import Course, EvaluationCriterion, Project, Evaluation, EvaluationScore
from modules.audit_logger import log_action
from config import DEFAULT_CRITERIA, TOTAL_MARKS

def list_courses(include_archived=False):
    with get_db() as db:
        q = select(Course).order_by(Course.academic_year.desc(), Course.semester.desc(), Course.course_code.asc())
        if not include_archived:
            q = q.where(Course.is_archived == False)
        return db.execute(q).scalars().all()

def get_course(course_id: int):
    with get_db() as db:
        return db.get(Course, course_id)

def create_course(data: dict, actor_user_id: int):
    with get_db() as db:
        code = (data.get("course_code") or "").strip().upper()
        name = (data.get("course_name") or "").strip()
        semester = (data.get("semester") or "").strip()
        year = (data.get("academic_year") or "").strip()
        dept = (data.get("department") or "").strip() or None
        if not all([code, name, semester, year]):
            raise ValueError("Course code, name, semester, and academic year are required.")
        exists = db.execute(select(Course).where(
            func.upper(Course.course_code) == code,
            Course.semester == semester,
            Course.academic_year == year
        )).scalar_one_or_none()
        if exists:
            raise ValueError("This course offering already exists (same code, semester, and academic year).")
        course = Course(course_code=code, course_name=name, semester=semester, academic_year=year,
                        department=dept, total_marks=TOTAL_MARKS, is_archived=False)
        db.add(course)
        db.flush()
        # default rubric
        for name_c, desc, pts, order in DEFAULT_CRITERIA:
            db.add(EvaluationCriterion(course_id=course.id, criterion_name=name_c, description=desc,
                                       maximum_points=float(pts), display_order=order, is_active=True))
        log_action(db, user_id=actor_user_id, action="create_course", entity_type="course", entity_id=course.id,
                   details=f"Created course {code} - {name} ({semester} {year})")
        return course.id

def update_course(course_id: int, data: dict, actor_user_id: int):
    with get_db() as db:
        course = db.get(Course, course_id)
        if not course:
            raise ValueError("Course not found.")
        code = (data.get("course_code") or "").strip().upper()
        name = (data.get("course_name") or "").strip()
        semester = (data.get("semester") or "").strip()
        year = (data.get("academic_year") or "").strip()
        dept = (data.get("department") or "").strip() or None
        if not all([code, name, semester, year]):
            raise ValueError("Course code, name, semester, and academic year are required.")
        dup = db.execute(select(Course).where(
            func.upper(Course.course_code) == code,
            Course.semester == semester,
            Course.academic_year == year,
            Course.id != course_id
        )).scalar_one_or_none()
        if dup:
            raise ValueError("Another course with the same code/semester/year exists.")
        course.course_code = code
        course.course_name = name
        course.semester = semester
        course.academic_year = year
        course.department = dept
        course.total_marks = TOTAL_MARKS
        log_action(db, user_id=actor_user_id, action="update_course", entity_type="course", entity_id=course.id,
                   details=f"Updated course {code}")
        return True

def set_course_archived(course_id: int, archived: bool, actor_user_id: int):
    with get_db() as db:
        course = db.get(Course, course_id)
        if not course:
            raise ValueError("Course not found.")
        course.is_archived = bool(archived)
        log_action(db, user_id=actor_user_id, action="archive_course" if archived else "unarchive_course",
                   entity_type="course", entity_id=course_id, details=f"archived={archived}")
        return True

def course_has_submitted_evaluations(db, course_id: int) -> bool:
    q = select(func.count()).select_from(Evaluation).join(Project, Evaluation.project_id == Project.id).where(
        Project.course_id == course_id,
        Evaluation.status == "Submitted"
    )
    return (db.execute(q).scalar() or 0) > 0

def course_has_any_evaluations(db, course_id: int) -> bool:
    q = select(func.count()).select_from(Evaluation).join(Project, Evaluation.project_id == Project.id).where(
        Project.course_id == course_id
    )
    return (db.execute(q).scalar() or 0) > 0

def get_course_criteria(course_id: int, include_inactive=False):
    with get_db() as db:
        q = select(EvaluationCriterion).where(EvaluationCriterion.course_id == course_id)
        if not include_inactive:
            q = q.where(EvaluationCriterion.is_active == True)
        q = q.order_by(EvaluationCriterion.display_order.asc(), EvaluationCriterion.id.asc())
        return db.execute(q).scalars().all()

def save_course_rubric(course_id: int, criteria_items: list[dict], actor_user_id: int):
    """
    criteria_items: list of dicts {id(optional), criterion_name, description, maximum_points, display_order, is_active}
    Replaces active rubric for course when no submitted evaluations exist.
    """
    with get_db() as db:
        course = db.get(Course, course_id)
        if not course:
            raise ValueError("Course not found.")
        if course_has_submitted_evaluations(db, course_id):
            raise ValueError("This course already has submitted evaluations. The rubric is locked to preserve historical records. "
                             "Reopen submitted evaluations to Draft only if you intend to revise them, or create a new course offering for a new rubric.")
        # Validate
        cleaned = []
        total = 0.0
        seen_names = set()
        for i, item in enumerate(criteria_items, start=1):
            name = (item.get("criterion_name") or "").strip()
            desc = (item.get("description") or "").strip() or None
            try:
                pts = float(item.get("maximum_points"))
            except Exception:
                raise ValueError(f"Invalid maximum points for criterion '{name or i}'.")
            if not name:
                raise ValueError("Each criterion must have a name.")
            key = name.lower()
            if key in seen_names:
                raise ValueError(f"Duplicate criterion name: {name}")
            seen_names.add(key)
            if pts <= 0:
                raise ValueError(f"Criterion '{name}' must have points greater than 0.")
            if pts > TOTAL_MARKS:
                raise ValueError(f"Criterion '{name}' cannot exceed {TOTAL_MARKS} points.")
            total += pts
            cleaned.append({
                "id": item.get("id"),
                "criterion_name": name,
                "description": desc,
                "maximum_points": round(pts, 2),
                "display_order": int(item.get("display_order") or i),
                "is_active": bool(item.get("is_active", True)),
            })
        total = round(total, 2)
        if abs(total - float(TOTAL_MARKS)) > 0.01:
            raise ValueError(f"Total maximum points must equal exactly {TOTAL_MARKS}. Current total: {total}.")
        if not any(c["is_active"] for c in cleaned):
            raise ValueError("At least one active criterion is required.")

        existing = db.execute(select(EvaluationCriterion).where(EvaluationCriterion.course_id == course_id)).scalars().all()
        existing_by_id = {c.id: c for c in existing}
        kept_ids = set()
        for item in cleaned:
            cid = item.get("id")
            if cid and cid in existing_by_id:
                c = existing_by_id[cid]
                # if criterion is referenced by any evaluation score, do not mutate its identity/points; but submitted-evals check above protects history.
                # drafts may exist; to be safe, if referenced by scores block structural change.
                ref_count = db.execute(select(func.count()).select_from(EvaluationScore).where(EvaluationScore.criterion_id == cid)).scalar() or 0
                if ref_count > 0:
                    # preserve snapshot safety: update only description/order/name? better block if referenced at all.
                    # but we already blocked submitted evals; drafts may reference. block if any refs.
                    raise ValueError("This rubric has draft evaluation scores referencing existing criteria. Delete/reset drafts before changing the rubric, or create a new course offering.")
                c.criterion_name = item["criterion_name"]
                c.description = item["description"]
                c.maximum_points = item["maximum_points"]
                c.display_order = item["display_order"]
                c.is_active = item["is_active"]
                kept_ids.add(cid)
            else:
                db.add(EvaluationCriterion(
                    course_id=course_id,
                    criterion_name=item["criterion_name"],
                    description=item["description"],
                    maximum_points=item["maximum_points"],
                    display_order=item["display_order"],
                    is_active=item["is_active"],
                ))
        # delete removed criteria that are unreferenced
        for cid, c in existing_by_id.items():
            if cid not in kept_ids:
                ref_count = db.execute(select(func.count()).select_from(EvaluationScore).where(EvaluationScore.criterion_id == cid)).scalar() or 0
                if ref_count > 0:
                    # deactivate instead of delete
                    c.is_active = False
                else:
                    db.delete(c)
        log_action(db, user_id=actor_user_id, action="update_rubric", entity_type="course", entity_id=course_id,
                   details=f"Rubric updated. Total={total}")
        return True
