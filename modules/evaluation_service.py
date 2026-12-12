from datetime import datetime
from sqlalchemy import select, func
from sqlalchemy.orm import joinedload
from database import get_db
from models import (
    Evaluation, EvaluationScore, EvaluationCriterion, Project, EvaluatorAssignment, User, Course
)
from modules.scoring_engine import (
    validate_submission_payload, build_score_rows, calculate_total, calculate_awarded_points, _round2
)
from modules.audit_logger import log_action
from config import TOTAL_MARKS

def get_active_criteria_for_course(db, course_id: int):
    criteria = db.execute(
        select(EvaluationCriterion)
        .where(EvaluationCriterion.course_id == course_id, EvaluationCriterion.is_active == True)
        .order_by(EvaluationCriterion.display_order.asc(), EvaluationCriterion.id.asc())
    ).scalars().all()
    return criteria

def get_criteria_rows(criteria):
    return [
        {
            "id": c.id,
            "criterion_name": c.criterion_name,
            "description": c.description,
            "maximum_points": float(c.maximum_points),
            "display_order": c.display_order,
        }
        for c in criteria
    ]

def get_or_create_evaluation(db, project_id: int, evaluator_id: int, student_id: int = None):
    q = select(Evaluation).where(
        Evaluation.project_id == project_id,
        Evaluation.evaluator_id == evaluator_id,
        Evaluation.student_id == student_id if student_id is not None else Evaluation.student_id.is_(None),
    )
    ev = db.execute(q).scalar_one_or_none()
    if ev:
        return ev, False
    ev = Evaluation(project_id=project_id, evaluator_id=evaluator_id, student_id=student_id, status="Draft", total_score=0.0)
    db.add(ev)
    db.flush()
    return ev, True

def get_evaluation_for_evaluator(db, project_id: int, evaluator_id: int, student_id: int = None):
    q = select(Evaluation).options(joinedload(Evaluation.scores)).where(
        Evaluation.project_id == project_id,
        Evaluation.evaluator_id == evaluator_id,
        Evaluation.student_id == student_id if student_id is not None else Evaluation.student_id.is_(None),
    )
    return db.execute(q).unique().scalar_one_or_none()

def can_evaluator_access_project(db, project_id: int, evaluator_id: int) -> bool:
    assignment = db.execute(
        select(EvaluatorAssignment).where(
            EvaluatorAssignment.project_id == project_id,
            EvaluatorAssignment.evaluator_id == evaluator_id,
        )
    ).scalar_one_or_none()
    return assignment is not None

def _upsert_scores(db, evaluation: Evaluation, score_rows: list[dict]):
    existing = {s.criterion_id: s for s in evaluation.scores}
    incoming_ids = set()
    for row in score_rows:
        cid = row["criterion_id"]
        incoming_ids.add(cid)
        if cid in existing:
            s = existing[cid]
            s.criterion_name_snapshot = row["criterion_name_snapshot"]
            s.selected_rating = row["selected_rating"]
            s.rating_percentage = row["rating_percentage"]
            s.maximum_points = row["maximum_points"]
            s.awarded_points = row["awarded_points"]
            s.comments = row["comments"]
        else:
            db.add(EvaluationScore(evaluation_id=evaluation.id, **row))
    # remove scores for criteria no longer active/present (e.g. rubric changed before submission)
    for cid, s in list(existing.items()):
        if cid not in incoming_ids:
            db.delete(s)

def save_draft(project_id: int, evaluator_id: int, ratings_by_criterion_id: dict, comments_by_criterion_id: dict, feedback: dict, actor_user_id: int, student_id: int = None):
    with get_db() as db:
        if not can_evaluator_access_project(db, project_id, evaluator_id):
            raise PermissionError("You are not assigned to this project.")
        project = db.get(Project, project_id)
        if not project:
            raise ValueError("Project not found.")
        if student_id is not None:
            from models import ProjectStudent
            link = db.execute(select(ProjectStudent).where(ProjectStudent.project_id == project_id, ProjectStudent.student_id == student_id)).scalar_one_or_none()
            if not link:
                raise ValueError("Selected student is not part of this project.")
        criteria = get_active_criteria_for_course(db, project.course_id)
        if not criteria:
            raise ValueError("No active evaluation criteria configured for this course.")
        criteria_rows = get_criteria_rows(criteria)
        ev, _ = get_or_create_evaluation(db, project_id, evaluator_id, student_id=student_id)
        if ev.status == "Submitted":
            raise ValueError("Submitted evaluations are locked and cannot be edited.")
        # For draft, allow partial ratings; compute total only for rated ones.
        # But we must store selected rating for rated criteria.
        score_rows = []
        total = 0.0
        for c in criteria_rows:
            cid = c["id"]
            rating = ratings_by_criterion_id.get(cid)
            if not rating:
                continue
            row = build_score_rows([c], {cid: rating}, {cid: (comments_by_criterion_id or {}).get(cid)})[0]
            score_rows.append(row)
            total += float(row["awarded_points"])
        # clear existing scores and re-add only rated ones (draft may be partial)
        for s in list(ev.scores):
            db.delete(s)
        db.flush()
        for row in score_rows:
            db.add(EvaluationScore(evaluation_id=ev.id, **row))
        ev.total_score = _round2(total)
        ev.overall_comments = (feedback.get("overall_comments") or "").strip() or None
        ev.strengths = (feedback.get("strengths") or "").strip() or None
        ev.areas_for_improvement = (feedback.get("areas_for_improvement") or "").strip() or None
        ev.recommendations = (feedback.get("recommendations") or "").strip() or None
        ev.status = "Draft"
        ev.updated_at = datetime.utcnow()
        log_action(db, user_id=actor_user_id, action="save_draft", entity_type="evaluation", entity_id=ev.id,
                   details=f"Draft saved for project {project_id} by evaluator {evaluator_id} student {student_id}")
        return ev.id

def submit_evaluation(project_id: int, evaluator_id: int, ratings_by_criterion_id: dict, comments_by_criterion_id: dict, feedback: dict, actor_user_id: int, student_id: int = None):
    with get_db() as db:
        if not can_evaluator_access_project(db, project_id, evaluator_id):
            raise PermissionError("You are not assigned to this project.")
        project = db.get(Project, project_id)
        if not project:
            raise ValueError("Project not found.")
        if student_id is not None:
            from models import ProjectStudent
            link = db.execute(select(ProjectStudent).where(ProjectStudent.project_id == project_id, ProjectStudent.student_id == student_id)).scalar_one_or_none()
            if not link:
                raise ValueError("Selected student is not part of this project.")
        criteria = get_active_criteria_for_course(db, project.course_id)
        if not criteria:
            raise ValueError("No active evaluation criteria configured for this course.")
        criteria_rows = get_criteria_rows(criteria)
        errors = validate_submission_payload(criteria_rows, ratings_by_criterion_id)
        if errors:
            raise ValueError("Cannot submit evaluation:\n- " + "\n- ".join(errors))
        ev, _ = get_or_create_evaluation(db, project_id, evaluator_id, student_id=student_id)
        if ev.status == "Submitted":
            raise ValueError("This evaluation has already been submitted and is locked.")
        score_rows = build_score_rows(criteria_rows, ratings_by_criterion_id, comments_by_criterion_id)
        # replace scores
        for s in list(ev.scores):
            db.delete(s)
        db.flush()
        for row in score_rows:
            db.add(EvaluationScore(evaluation_id=ev.id, **row))
        total = _round2(sum(r["awarded_points"] for r in score_rows))
        max_total = _round2(sum(r["maximum_points"] for r in score_rows))
        if abs(max_total - float(TOTAL_MARKS)) > 0.01:
            raise ValueError(f"Rubric total must be {TOTAL_MARKS}.")
        if total > max_total:
            total = max_total
        ev.total_score = total
        ev.overall_comments = (feedback.get("overall_comments") or "").strip() or None
        ev.strengths = (feedback.get("strengths") or "").strip() or None
        ev.areas_for_improvement = (feedback.get("areas_for_improvement") or "").strip() or None
        ev.recommendations = (feedback.get("recommendations") or "").strip() or None
        ev.status = "Submitted"
        ev.submitted_at = datetime.utcnow()
        ev.updated_at = datetime.utcnow()
        log_action(db, user_id=actor_user_id, action="submit_evaluation", entity_type="evaluation", entity_id=ev.id,
                   details=f"Evaluation submitted for project {project_id} by evaluator {evaluator_id} student {student_id}, score={total}/{max_total}")
        return ev.id, total

def reopen_evaluation(evaluation_id: int, actor_user_id: int, reason: str = ""):
    with get_db() as db:
        ev = db.get(Evaluation, evaluation_id)
        if not ev:
            raise ValueError("Evaluation not found.")
        ev.status = "Draft"
        ev.submitted_at = None
        ev.updated_at = datetime.utcnow()
        log_action(db, user_id=actor_user_id, action="reopen_evaluation", entity_type="evaluation", entity_id=evaluation_id,
                   details=f"Evaluation reopened. Reason: {reason or 'N/A'}")
        return True

def get_project_consolidation(db, project_id: int, method: str = "Simple Average"):
    # only submitted evaluations count
    submitted = db.execute(
        select(Evaluation).options(joinedload(Evaluation.evaluator))
        .where(Evaluation.project_id == project_id, Evaluation.status == "Submitted")
    ).unique().scalars().all()
    scores = [float(e.total_score) for e in submitted]
    count = len(scores)
    avg = None
    if count:
        if method == "Weighted Average":
            # weight by evaluator assignment weight (default 1.0)
            weighted_sum = 0.0
            weight_total = 0.0
            for e in submitted:
                assignment = db.execute(
                    select(EvaluatorAssignment).where(
                        EvaluatorAssignment.project_id == project_id,
                        EvaluatorAssignment.evaluator_id == e.evaluator_id
                    )
                ).scalar_one_or_none()
                w = float(assignment.weight) if assignment and assignment.weight is not None else 1.0
                if w < 0:
                    w = 0.0
                weighted_sum += float(e.total_score) * w
                weight_total += w
            avg = _round2(weighted_sum / weight_total) if weight_total > 0 else _round2(sum(scores) / count)
        else:
            avg = _round2(sum(scores) / count)
    return {
        "submitted_count": count,
        "scores": scores,
        "average": avg,
        "highest": _round2(max(scores)) if scores else None,
        "lowest": _round2(min(scores)) if scores else None,
        "method": method,
        "evaluations": submitted,
    }

def delete_draft_evaluation(evaluation_id: int, actor_user_id: int):
    with get_db() as db:
        ev = db.get(Evaluation, evaluation_id)
        if not ev:
            raise ValueError("Evaluation not found.")
        if ev.status == "Submitted":
            raise ValueError("Submitted evaluations cannot be deleted. Reopen first if necessary.")
        pid = ev.project_id
        eid = ev.evaluator_id
        db.delete(ev)
        log_action(db, user_id=actor_user_id, action="delete_draft_evaluation", entity_type="evaluation", entity_id=evaluation_id,
                   details=f"Draft evaluation deleted (project {pid}, evaluator {eid}).")
        return True
