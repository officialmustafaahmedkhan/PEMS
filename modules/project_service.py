import os
from datetime import datetime
from io import BytesIO
import pandas as pd
from sqlalchemy import select, func
from sqlalchemy.orm import joinedload
from database import get_db
from models import Project, ProjectStudent, Student, Course, EvaluatorAssignment, Evaluation, User
from modules.audit_logger import log_action
from config import UPLOAD_DIR, ALLOWED_UPLOAD_EXTENSIONS, MAX_UPLOAD_MB

def _sanitize_filename(name: str) -> str:
    name = os.path.basename(name or "upload")
    keep = []
    for ch in name:
        if ch.isalnum() or ch in ("-", "_", "."):
            keep.append(ch)
        else:
            keep.append("_")
    cleaned = "".join(keep).strip("._") or "upload"
    return cleaned[:120]

_FILE_SIGNATURES = {
    ".pdf": (b"%PDF",),
    ".zip": (b"PK\x03\x04",),
    ".doc": (b"\xd0\xcf\x11\xe0",),
    ".ppt": (b"\xd0\xcf\x11\xe0",),
    ".docx": (b"PK\x03\x04",),
    ".pptx": (b"PK\x03\x04",),
    ".png": (b"\x89PNG",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
}


def _has_valid_signature(data: bytes, ext: str) -> bool:
    """Reject renamed/malformed files: extension alone is not enough."""
    signatures = _FILE_SIGNATURES.get(ext)
    if not signatures:
        return False
    head = bytes(data[:8])
    return any(head.startswith(sig) for sig in signatures)


def save_uploaded_document(uploaded_file) -> str:
    """Save an uploaded document and return only its storage key (never a server path)."""
    if uploaded_file is None:
        return None
    name = uploaded_file.name
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_UPLOAD_EXTENSIONS))}")
    data = bytes(uploaded_file.getbuffer())
    size_mb = len(data) / (1024 * 1024)
    if size_mb > MAX_UPLOAD_MB:
        raise ValueError(f"File too large ({size_mb:.1f} MB). Maximum is {MAX_UPLOAD_MB} MB.")
    if not _has_valid_signature(data, ext):
        raise ValueError("The file content does not match its extension. Upload a valid document.")
    ts = datetime.utcnow().strftime("%Y%m%d%H%M%S%f")
    safe = _sanitize_filename(name)
    key = f"{ts}_{safe}"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with open(UPLOAD_DIR / key, "wb") as f:
        f.write(data)
    return key


def delete_uploaded_document(storage_key: str):
    """Best-effort cleanup so removed documents do not accumulate on disk."""
    if not storage_key:
        return
    try:
        target = (UPLOAD_DIR / os.path.basename(str(storage_key))).resolve()
        if UPLOAD_DIR.resolve() in target.parents:
            target.unlink(missing_ok=True)
    except Exception:
        pass

def list_projects(course_id=None):
    with get_db() as db:
        q = select(Project).options(
            joinedload(Project.course),
            joinedload(Project.student_links).joinedload(ProjectStudent.student),
            joinedload(Project.assignments).joinedload(EvaluatorAssignment.evaluator),
        )
        if course_id:
            q = q.where(Project.course_id == course_id)
        q = q.order_by(Project.created_at.desc())
        return db.execute(q).unique().scalars().all()

def get_project(project_id: int):
    with get_db() as db:
        return db.execute(
            select(Project).options(
                joinedload(Project.course),
                joinedload(Project.student_links).joinedload(ProjectStudent.student),
                joinedload(Project.assignments).joinedload(EvaluatorAssignment.evaluator),
            ).where(Project.id == project_id)
        ).unique().scalar_one_or_none()

def create_project(data: dict, student_ids: list[int], evaluator_ids: list[int], actor_user_id: int, documentation_file=None):
    with get_db() as db:
        title = (data.get("project_title") or "").strip()
        course_id = data.get("course_id")
        if not title:
            raise ValueError("Project title is required.")
        if not course_id:
            raise ValueError("Course is required.")
        course = db.get(Course, int(course_id))
        if not course:
            raise ValueError("Selected course not found.")
        doc_path = save_uploaded_document(documentation_file) if documentation_file else None
        submission_date = data.get("submission_date")
        if isinstance(submission_date, str) and submission_date.strip():
            try:
                submission_date = datetime.fromisoformat(submission_date)
            except Exception:
                submission_date = None
        if hasattr(submission_date, "year") and not isinstance(submission_date, datetime):
            # date object
            submission_date = datetime(submission_date.year, submission_date.month, submission_date.day)
        project = Project(
            project_title=title,
            course_id=int(course_id),
            group_number=(data.get("group_number") or "").strip() or None,
            project_description=(data.get("project_description") or "").strip() or None,
            project_category=(data.get("project_category") or "").strip() or None,
            submission_date=submission_date,
            documentation_path=doc_path,
        )
        db.add(project)
        db.flush()
        for sid in set(student_ids or []):
            if db.get(Student, int(sid)):
                db.add(ProjectStudent(project_id=project.id, student_id=int(sid)))
        for eid in set(evaluator_ids or []):
            u = db.get(User, int(eid))
            if u and u.role == "Evaluator" and u.is_active:
                db.add(EvaluatorAssignment(project_id=project.id, evaluator_id=int(eid)))
        log_action(db, user_id=actor_user_id, action="create_project", entity_type="project", entity_id=project.id,
                   details=f"Created project '{title}'")
        return project.id

def update_project(project_id: int, data: dict, student_ids: list[int], evaluator_ids: list[int], actor_user_id: int, documentation_file=None, remove_document=False):
    with get_db() as db:
        project = db.get(Project, project_id)
        if not project:
            raise ValueError("Project not found.")
        old_document = project.documentation_path
        title = (data.get("project_title") or "").strip()
        course_id = data.get("course_id")
        if not title:
            raise ValueError("Project title is required.")
        if not course_id:
            raise ValueError("Course is required.")
        course = db.get(Course, int(course_id))
        if not course:
            raise ValueError("Selected course not found.")
        # prevent moving course if evaluations exist and rubric differs? keep simple: block course change if any evaluations exist.
        if int(course_id) != project.course_id:
            eval_count = db.execute(select(func.count()).select_from(Evaluation).where(Evaluation.project_id == project_id)).scalar() or 0
            if eval_count > 0:
                raise ValueError("Cannot change the course of a project that already has evaluations.")
        project.project_title = title
        project.course_id = int(course_id)
        project.group_number = (data.get("group_number") or "").strip() or None
        project.project_description = (data.get("project_description") or "").strip() or None
        project.project_category = (data.get("project_category") or "").strip() or None
        submission_date = data.get("submission_date")
        if hasattr(submission_date, "year") and not isinstance(submission_date, datetime):
            submission_date = datetime(submission_date.year, submission_date.month, submission_date.day)
        project.submission_date = submission_date
        if documentation_file is not None:
            project.documentation_path = save_uploaded_document(documentation_file)
        elif remove_document:
            project.documentation_path = None
        if project.documentation_path != old_document:
            delete_uploaded_document(old_document)

        # update students
        existing_students = {ps.student_id for ps in db.execute(select(ProjectStudent).where(ProjectStudent.project_id == project_id)).scalars().all()}
        new_students = set(int(s) for s in (student_ids or []))
        for sid in existing_students - new_students:
            ps = db.execute(select(ProjectStudent).where(ProjectStudent.project_id == project_id, ProjectStudent.student_id == sid)).scalar_one_or_none()
            if ps:
                db.delete(ps)
        for sid in new_students - existing_students:
            if db.get(Student, sid):
                db.add(ProjectStudent(project_id=project_id, student_id=sid))

        # update evaluator assignments (do not remove assignments that already have evaluations)
        existing_assignments = db.execute(select(EvaluatorAssignment).where(EvaluatorAssignment.project_id == project_id)).scalars().all()
        existing_eids = {a.evaluator_id for a in existing_assignments}
        new_eids = set(int(e) for e in (evaluator_ids or []))
        for a in existing_assignments:
            if a.evaluator_id not in new_eids:
                has_eval = db.execute(select(func.count()).select_from(Evaluation).where(Evaluation.project_id == project_id, Evaluation.evaluator_id == a.evaluator_id)).scalar() or 0
                if has_eval > 0:
                    raise ValueError("Cannot remove an evaluator who already has an evaluation record for this project. Reopen/delete is not allowed here; keep the assignment.")
                db.delete(a)
        for eid in new_eids - existing_eids:
            u = db.get(User, eid)
            if u and u.role == "Evaluator":
                db.add(EvaluatorAssignment(project_id=project_id, evaluator_id=eid))

        log_action(db, user_id=actor_user_id, action="update_project", entity_type="project", entity_id=project_id, details=f"Updated project '{title}'")
        return True

def delete_project(project_id: int, actor_user_id: int):
    with get_db() as db:
        project = db.get(Project, project_id)
        if not project:
            raise ValueError("Project not found.")
        eval_count = db.execute(select(func.count()).select_from(Evaluation).where(Evaluation.project_id == project_id)).scalar() or 0
        if eval_count > 0:
            raise ValueError("Cannot delete a project that has evaluation records. Keep it for audit/history.")
        db.delete(project)
        delete_uploaded_document(project.documentation_path)
        log_action(db, user_id=actor_user_id, action="delete_project", entity_type="project", entity_id=project_id, details="Project deleted")
        return True

def import_projects_from_excel(file_bytes: bytes, actor_user_id: int) -> dict:
    df = pd.read_excel(BytesIO(file_bytes))
    col_map = {}
    for c in df.columns:
        k = str(c).strip().lower().replace("-", " ").replace("_", " ")
        k = " ".join(k.split())
        if k in ("project title", "title", "project name", "name"):
            col_map[c] = "project_title"
        elif k in ("course code", "code", "course", "course no", "course number"):
            col_map[c] = "course_code"
        elif k in ("semester", "sem"):
            col_map[c] = "semester"
        elif k in ("academic year", "year", "session", "academic session"):
            col_map[c] = "academic_year"
        elif k in ("group number", "group", "group no", "group id"):
            col_map[c] = "group_number"
        elif k in ("student registration numbers", "registration numbers", "students", "student registrations", "registration no", "reg no", "student reg no", "student registration no", "roll no", "roll numbers"):
            col_map[c] = "student_registration_numbers"
        elif k in ("project description", "description", "details"):
            col_map[c] = "project_description"
        elif k in ("project category", "category", "type"):
            col_map[c] = "project_category"
        elif k in ("submission date", "date", "due date"):
            col_map[c] = "submission_date"
        elif k in ("evaluator emails", "evaluators", "evaluator email", "evaluator", "assigned evaluators"):
            col_map[c] = "evaluator_emails"
    df = df.rename(columns=col_map)
    required = {"project_title", "course_code"}
    if not required.issubset(set(df.columns)):
        found = [str(c).strip() for c in df.columns]
        missing = sorted(required - set(df.columns))
        raise ValueError(
            "Excel must contain at least: Project Title, Course Code. "
            f"Missing: {', '.join(missing)}. Detected columns: {', '.join(found)}. "
            "Optional: Semester, Academic Year, Group Number, Student Registration Numbers, Project Description, Project Category, Submission Date, Evaluator Emails."
        )
    df = df.fillna("")

    created = 0
    skipped = []
    with get_db() as db:
        for idx, row in df.iterrows():
            rownum = idx + 2
            title = str(row.get("project_title", "")).strip()
            code = str(row.get("course_code", "")).strip().upper()
            semester = str(row.get("semester", "")).strip()
            year = str(row.get("academic_year", "")).strip()
            if not title and not code:
                continue
            if not title or not code:
                skipped.append(f"Row {rownum}: missing required fields (Project Title / Course Code).")
                continue

            course = None
            if semester and year:
                course = db.execute(select(Course).where(
                    func.upper(Course.course_code) == code,
                    func.lower(Course.semester) == semester.lower(),
                    func.lower(Course.academic_year) == year.lower()
                )).scalar_one_or_none()
            if not course:
                matches = db.execute(select(Course).where(func.upper(Course.course_code) == code)).scalars().all()
                if len(matches) == 1:
                    course = matches[0]
                elif len(matches) > 1 and (not semester or not year):
                    skipped.append(f"Row {rownum}: multiple courses found for {code}. Provide Semester and Academic Year. Available: " +
                                   "; ".join([f"{c.course_code} ({c.semester} {c.academic_year})" for c in matches]))
                    continue
                elif not matches:
                    available = db.execute(select(Course)).scalars().all()
                    skipped.append(f"Row {rownum}: course not found for {code}. Available courses: " +
                                   "; ".join([f"{c.course_code} ({c.semester} {c.academic_year})" for c in available]))
                    continue
                else:
                    available = db.execute(select(Course)).scalars().all()
                    skipped.append(f"Row {rownum}: course not found for {code} / {semester} / {year}. Available courses: " +
                                   "; ".join([f"{c.course_code} ({c.semester} {c.academic_year})" for c in available]))
                    continue

            # parse date
            sub_date = None
            raw_date = row.get("submission_date", "")
            if str(raw_date).strip():
                try:
                    if hasattr(raw_date, "date") and not isinstance(raw_date, str):
                        # pandas Timestamp/datetime
                        sub_date = pd.to_datetime(raw_date).to_pydatetime()
                    else:
                        sub_date = datetime.fromisoformat(str(raw_date).strip())
                except Exception:
                    try:
                        sub_date = pd.to_datetime(str(raw_date).strip(), dayfirst=True).to_pydatetime()
                    except Exception:
                        skipped.append(f"Row {rownum}: invalid submission date '{raw_date}'.")
                        continue

            project = Project(
                project_title=title,
                course_id=course.id,
                group_number=str(row.get("group_number", "")).strip() or None,
                project_description=str(row.get("project_description", "")).strip() or None,
                project_category=str(row.get("project_category", "")).strip() or None,
                submission_date=sub_date,
                documentation_path=None,
            )
            db.add(project)
            db.flush()

            # students
            raw_students = str(row.get("student_registration_numbers", "")).strip()
            if raw_students:
                parts = [p.strip() for p in raw_students.replace(";", ",").split(",") if p.strip()]
                for reg in parts:
                    student = db.execute(select(Student).where(func.lower(Student.registration_number) == reg.lower())).scalar_one_or_none()
                    if not student:
                        skipped.append(f"Row {rownum}: student registration '{reg}' not found (project created without this student).")
                        continue
                    exists = db.execute(select(ProjectStudent).where(ProjectStudent.project_id == project.id, ProjectStudent.student_id == student.id)).scalar_one_or_none()
                    if not exists:
                        db.add(ProjectStudent(project_id=project.id, student_id=student.id))

            # evaluators
            raw_evals = str(row.get("evaluator_emails", "")).strip()
            if raw_evals:
                parts = [p.strip().lower() for p in raw_evals.replace(";", ",").split(",") if p.strip()]
                for em in parts:
                    ev = db.execute(select(User).where(func.lower(User.email) == em, User.role == "Evaluator")).scalar_one_or_none()
                    if not ev:
                        skipped.append(f"Row {rownum}: evaluator '{em}' not found (project created without this assignment).")
                        continue
                    exists = db.execute(select(EvaluatorAssignment).where(EvaluatorAssignment.project_id == project.id, EvaluatorAssignment.evaluator_id == ev.id)).scalar_one_or_none()
                    if not exists:
                        db.add(EvaluatorAssignment(project_id=project.id, evaluator_id=ev.id))

            created += 1
        log_action(db, user_id=actor_user_id, action="import_projects", entity_type="project", entity_id=None,
                   details=f"Bulk project import. created={created}, skipped={len(skipped)}")
    return {"created": created, "skipped": skipped}
