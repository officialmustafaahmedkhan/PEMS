import pandas as pd
from io import BytesIO
from sqlalchemy import select, func
from database import get_db
from models import Student, ProjectStudent
from modules.audit_logger import log_action

def list_students():
    with get_db() as db:
        return db.execute(select(Student).order_by(Student.registration_number.asc())).scalars().all()

def create_student(data: dict, actor_user_id: int):
    with get_db() as db:
        reg = (data.get("registration_number") or "").strip()
        name = (data.get("student_name") or "").strip()
        email = (data.get("email") or "").strip() or None
        dept = (data.get("department") or "").strip() or None
        if not reg or not name:
            raise ValueError("Registration number and student name are required.")
        exists = db.execute(select(Student).where(func.lower(Student.registration_number) == reg.lower())).scalar_one_or_none()
        if exists:
            raise ValueError("A student with this registration number already exists.")
        s = Student(registration_number=reg, student_name=name, email=email, department=dept)
        db.add(s)
        db.flush()
        log_action(db, user_id=actor_user_id, action="create_student", entity_type="student", entity_id=s.id, details=f"Created student {reg}")
        return s.id

def update_student(student_id: int, data: dict, actor_user_id: int):
    with get_db() as db:
        s = db.get(Student, student_id)
        if not s:
            raise ValueError("Student not found.")
        reg = (data.get("registration_number") or "").strip()
        name = (data.get("student_name") or "").strip()
        email = (data.get("email") or "").strip() or None
        dept = (data.get("department") or "").strip() or None
        if not reg or not name:
            raise ValueError("Registration number and student name are required.")
        dup = db.execute(select(Student).where(func.lower(Student.registration_number) == reg.lower(), Student.id != student_id)).scalar_one_or_none()
        if dup:
            raise ValueError("Another student with this registration number exists.")
        s.registration_number = reg
        s.student_name = name
        s.email = email
        s.department = dept
        log_action(db, user_id=actor_user_id, action="update_student", entity_type="student", entity_id=s.id, details=f"Updated student {reg}")
        return True

def delete_student(student_id: int, actor_user_id: int):
    with get_db() as db:
        s = db.get(Student, student_id)
        if not s:
            raise ValueError("Student not found.")
        ref = db.execute(select(func.count()).select_from(ProjectStudent).where(ProjectStudent.student_id == student_id)).scalar() or 0
        if ref > 0:
            raise ValueError("Cannot delete this student because they are assigned to one or more projects.")
        db.delete(s)
        log_action(db, user_id=actor_user_id, action="delete_student", entity_type="student", entity_id=student_id, details="Student deleted")
        return True

def import_students_from_excel(file_bytes: bytes, actor_user_id: int) -> dict:
    # Expected columns: Registration Number, Student Name, Email, Department
    df = pd.read_excel(BytesIO(file_bytes))
    # normalize columns
    col_map = {}
    for c in df.columns:
        k = str(c).strip().lower()
        if k in ("registration number", "registration_number", "reg no", "reg_no", "registration no"):
            col_map[c] = "registration_number"
        elif k in ("student name", "student_name", "name", "full name"):
            col_map[c] = "student_name"
        elif k in ("email", "email address"):
            col_map[c] = "email"
        elif k in ("department", "dept"):
            col_map[c] = "department"
    df = df.rename(columns=col_map)
    required = {"registration_number", "student_name"}
    if not required.issubset(set(df.columns)):
        raise ValueError("Excel must contain columns: Registration Number, Student Name (Email and Department optional).")
    df = df.fillna("")
    created = 0
    skipped = []
    with get_db() as db:
        for idx, row in df.iterrows():
            reg = str(row.get("registration_number", "")).strip()
            name = str(row.get("student_name", "")).strip()
            email = str(row.get("email", "")).strip() or None
            dept = str(row.get("department", "")).strip() or None
            if not reg and not name:
                continue
            if not reg or not name:
                skipped.append(f"Row {idx+2}: missing registration number or name")
                continue
            exists = db.execute(select(Student).where(func.lower(Student.registration_number) == reg.lower())).scalar_one_or_none()
            if exists:
                skipped.append(f"Row {idx+2}: duplicate registration number {reg}")
                continue
            db.add(Student(registration_number=reg, student_name=name, email=email, department=dept))
            created += 1
        log_action(db, user_id=actor_user_id, action="import_students", entity_type="student", entity_id=None,
                   details=f"Imported students. created={created}, skipped={len(skipped)}")
    return {"created": created, "skipped": skipped}
