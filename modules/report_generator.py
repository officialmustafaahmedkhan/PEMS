from sqlalchemy import select, func
from sqlalchemy.orm import joinedload
from database import get_db
from models import Project, ProjectStudent, Student, Course, Evaluation, EvaluationScore, EvaluatorAssignment, User
from modules.evaluation_service import get_project_consolidation
from config import INSTITUTION_NAME, TOTAL_MARKS
from pathlib import Path

def _logo_path():
    p = Path(__file__).resolve().parent.parent / "assets" / "logo.png"
    return str(p) if p.exists() else None

def get_project_report(project_id: int, method: str = "Simple Average") -> dict:
    with get_db() as db:
        project = db.execute(
            select(Project).options(
                joinedload(Project.course),
                joinedload(Project.student_links).joinedload(ProjectStudent.student),
                joinedload(Project.evaluations).joinedload(Evaluation.evaluator),
                joinedload(Project.evaluations).joinedload(Evaluation.student),
                joinedload(Project.evaluations).joinedload(Evaluation.scores),
                joinedload(Project.assignments),
            ).where(Project.id == project_id)
        ).unique().scalar_one_or_none()
        if not project:
            raise ValueError("Project not found.")
        evals = []
        for ev in sorted(project.evaluations, key=lambda x: ((x.student.student_name if x.student else ""), x.evaluator.full_name or "")):
            scores = sorted(ev.scores, key=lambda s: s.id)
            evals.append({
                "student_name": ev.student.student_name if ev.student else "(Group/Legacy)",
                "evaluator_name": ev.evaluator.full_name,
                "evaluator_email": ev.evaluator.email,
                "status": ev.status,
                "total_score": float(ev.total_score or 0),
                "max_score": float(sum(s.maximum_points for s in scores) or TOTAL_MARKS),
                "submitted_at": ev.submitted_at,
                "overall_comments": ev.overall_comments,
                "strengths": ev.strengths,
                "areas_for_improvement": ev.areas_for_improvement,
                "recommendations": ev.recommendations,
                "scores": [
                    {
                        "criterion_name": s.criterion_name_snapshot,
                        "selected_rating": s.selected_rating,
                        "awarded_points": float(s.awarded_points),
                        "maximum_points": float(s.maximum_points),
                        "comments": s.comments,
                    } for s in scores
                ],
            })
        consolidation = get_project_consolidation(db, project_id, method=method)
        # remove ORM objects from consolidation for serialization safety
        consolidation = {k: v for k, v in consolidation.items() if k != "evaluations"}
        return {
            "institution_name": INSTITUTION_NAME,
            "logo_path": _logo_path(),
            "project_id": project.id,
            "project_title": project.project_title,
            "group_number": project.group_number,
            "project_description": project.project_description,
            "course_code": project.course.course_code,
            "course_name": project.course.course_name,
            "semester": project.course.semester,
            "academic_year": project.course.academic_year,
            "department": project.course.department,
            "students": [ps.student.student_name for ps in project.student_links],
            "evaluations": evals,
            "consolidation": consolidation,
        }

def get_course_report(course_id: int, method: str = "Simple Average") -> dict:
    with get_db() as db:
        course = db.get(Course, course_id)
        if not course:
            raise ValueError("Course not found.")
        projects = db.execute(
            select(Project).options(
                joinedload(Project.student_links).joinedload(ProjectStudent.student),
                joinedload(Project.assignments),
            ).where(Project.course_id == course_id).order_by(Project.project_title.asc())
        ).unique().scalars().all()
        project_rows = []
        total_assigned = 0
        total_completed = 0
        for p in projects:
            assigned = len(p.assignments)
            consolidation = get_project_consolidation(db, p.id, method=method)
            submitted = consolidation["submitted_count"]
            pending = max(assigned - submitted, 0)
            total_assigned += assigned
            total_completed += submitted
            avg = consolidation["average"]
            project_rows.append({
                "project_id": p.id,
                "project_title": p.project_title,
                "group_number": p.group_number,
                "students": [ps.student.student_name for ps in p.student_links],
                "submitted_count": submitted,
                "pending_count": pending,
                "average": avg,
                "highest": consolidation["highest"],
                "lowest": consolidation["lowest"],
                "percentage": round((avg / TOTAL_MARKS) * 100, 2) if avg is not None else None,
            })
        return {
            "institution_name": INSTITUTION_NAME,
            "course_id": course.id,
            "course_code": course.course_code,
            "course_name": course.course_name,
            "semester": course.semester,
            "academic_year": course.academic_year,
            "department": course.department,
            "total_projects": len(projects),
            "assigned_evaluations": total_assigned,
            "completed_evaluations": total_completed,
            "pending_evaluations": max(total_assigned - total_completed, 0),
            "projects": project_rows,
        }

def get_evaluator_report() -> dict:
    with get_db() as db:
        evaluators = db.execute(select(User).where(User.role == "Evaluator").order_by(User.full_name.asc())).scalars().all()
        rows = []
        for ev in evaluators:
            assigned = db.execute(select(func.count()).select_from(EvaluatorAssignment).where(EvaluatorAssignment.evaluator_id == ev.id)).scalar() or 0
            completed = db.execute(select(func.count()).select_from(Evaluation).where(Evaluation.evaluator_id == ev.id, Evaluation.status == "Submitted")).scalar() or 0
            pending = max(assigned - completed, 0)
            pct = round((completed / assigned) * 100, 2) if assigned else 0.0
            rows.append({
                "evaluator_id": ev.id,
                "full_name": ev.full_name,
                "email": ev.email,
                "department": ev.department,
                "assigned": assigned,
                "completed": completed,
                "pending": pending,
                "completion_pct": pct,
            })
        return {"institution_name": INSTITUTION_NAME, "evaluators": rows}
