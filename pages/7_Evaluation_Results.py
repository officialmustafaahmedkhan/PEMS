import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import joinedload
from database import init_db, get_db
from auth import require_role
from modules.ui import page_setup, top_header
from modules.nav import render_sidebar
from modules.evaluation_service import get_project_consolidation, reopen_evaluation, delete_draft_evaluation
from models import Project, ProjectStudent, Course, Evaluation, EvaluatorAssignment
from config import TOTAL_MARKS

init_db()
page_setup("Evaluation Results", icon="📝")
user = require_role("Administrator")
render_sidebar()

top_header("Evaluation Results", "View individual evaluator scores, consolidated project results, and manage submissions.")

with get_db() as db:
    projects = db.execute(
        select(Project).options(
            joinedload(Project.course),
            joinedload(Project.student_links).joinedload(ProjectStudent.student),
            joinedload(Project.assignments).joinedload(EvaluatorAssignment.evaluator),
        ).order_by(Project.created_at.desc())
    ).unique().scalars().all()
    evaluations = db.execute(
        select(Evaluation).options(joinedload(Evaluation.evaluator), joinedload(Evaluation.student), joinedload(Evaluation.project).joinedload(Project.course))
        .order_by(Evaluation.updated_at.desc())
    ).unique().scalars().all()

# Filters
courses = sorted({f"{p.course.course_code} - {p.course.course_name} ({p.course.semester} {p.course.academic_year})" for p in projects if p.course})
f1, f2, f3, f4 = st.columns(4)
course_filter = f1.selectbox("Course", ["All"] + courses)
status_filter = f2.selectbox("Evaluation Status", ["All", "Submitted", "Draft"])
search = f3.text_input("Search project / evaluator")
consolidation_method = f4.selectbox("Consolidation Method", ["Simple Average", "Weighted Average"])

# Consolidated project results
st.subheader("Consolidated Project Results")
proj_rows = []
for p in projects:
    course_label = f"{p.course.course_code} - {p.course.course_name} ({p.course.semester} {p.course.academic_year})" if p.course else ""
    if course_filter != "All" and course_label != course_filter:
        continue
    student_names = ", ".join([ps.student.student_name for ps in p.student_links])
    blob = f"{p.project_title} {student_names} {course_label}".lower()
    if search and search.lower() not in blob:
        continue
    with get_db() as db:
        cons = get_project_consolidation(db, p.id, method=consolidation_method)
    assigned_count = len(p.assignments)
    pending = max(assigned_count - cons["submitted_count"], 0)
    avg = cons["average"]
    proj_rows.append({
        "Project": p.project_title,
        "Course": course_label,
        "Group": p.group_number or "-",
        "Students": student_names or "-",
        "Assigned": assigned_count,
        "Submitted": cons["submitted_count"],
        "Pending": pending,
        "Average / 35": f"{avg:.2f}" if avg is not None else "-",
        "Highest": f"{cons['highest']:.2f}" if cons["highest"] is not None else "-",
        "Lowest": f"{cons['lowest']:.2f}" if cons["lowest"] is not None else "-",
        "Percentage": f"{(avg/TOTAL_MARKS*100):.2f}%" if avg is not None else "-",
    })
st.dataframe(pd.DataFrame(proj_rows), use_container_width=True, hide_index=True)

st.divider()
st.subheader("Individual Evaluator Scores")
eval_rows = []
for ev in evaluations:
    p = ev.project
    course_label = f"{p.course.course_code} - {p.course.course_name} ({p.course.semester} {p.course.academic_year})" if p and p.course else ""
    if course_filter != "All" and course_label != course_filter:
        continue
    if status_filter != "All" and ev.status != status_filter:
        continue
    blob = f"{p.project_title if p else ''} {ev.evaluator.full_name if ev.evaluator else ''}".lower()
    if search and search.lower() not in blob:
        continue
    eval_rows.append({
        "Evaluation ID": ev.id,
        "Project": p.project_title if p else "",
        "Course": course_label,
        "Student": (ev.student.student_name if getattr(ev, "student", None) else "(Group/Legacy)"),
        "Evaluator": ev.evaluator.full_name if ev.evaluator else "",
        "Status": ev.status,
        "Score / 35": f"{float(ev.total_score):.2f}",
        "Submitted At": ev.submitted_at.strftime("%Y-%m-%d %H:%M") if ev.submitted_at else "-",
        "Last Updated": ev.updated_at.strftime("%Y-%m-%d %H:%M") if ev.updated_at else "-",
    })
st.dataframe(pd.DataFrame(eval_rows), use_container_width=True, hide_index=True)

st.divider()
st.subheader("Reopen Submitted Evaluation")
st.caption("Reopening moves a submitted evaluation back to Draft so the evaluator can edit and resubmit. This action is logged.")
submitted_evals = [ev for ev in evaluations if ev.status == "Submitted"]
if not submitted_evals:
    st.info("No submitted evaluations to reopen.")
else:
    options = {f"#{ev.id} - {ev.project.project_title} / {ev.evaluator.full_name} ({float(ev.total_score):.2f}/35)": ev.id for ev in submitted_evals}
    sel = st.selectbox("Select submitted evaluation", list(options.keys()))
    reason = st.text_input("Reason for reopening (optional)")
    confirm = st.checkbox("I understand this will unlock the evaluation for editing.")
    if st.button("Reopen Evaluation", type="primary", disabled=not confirm):
        try:
            reopen_evaluation(options[sel], user["id"], reason)
            st.success("Evaluation reopened as Draft.")
            st.rerun()
        except Exception as e:
            st.error(str(e))

st.divider()
st.subheader("Delete Draft Evaluation")
st.caption("Draft evaluations can be deleted by administrators if a rubric reset is needed. Submitted evaluations must be reopened first (and are not deleted here).")
draft_evals = [ev for ev in evaluations if ev.status == "Draft"]
if not draft_evals:
    st.info("No draft evaluations.")
else:
    d_options = {f"#{ev.id} - {ev.project.project_title} / {ev.evaluator.full_name} (Draft, {float(ev.total_score):.2f}/35)": ev.id for ev in draft_evals}
    d_sel = st.selectbox("Select draft evaluation to delete", list(d_options.keys()), key="del_draft_sel")
    d_confirm = st.checkbox("I understand this will permanently delete the selected draft evaluation.", key="del_draft_confirm")
    if st.button("Delete Draft Evaluation", type="secondary", disabled=not d_confirm):
        try:
            delete_draft_evaluation(d_options[d_sel], user["id"])
            st.success("Draft evaluation deleted.")
            st.rerun()
        except Exception as e:
            st.error(str(e))
