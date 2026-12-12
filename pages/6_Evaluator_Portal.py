import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.orm import joinedload
from database import init_db, get_db
from auth import require_role
from modules.ui import page_setup, top_header, kpi_card
from modules.nav import render_sidebar
from modules.evaluation_service import (
    get_active_criteria_for_course, get_criteria_rows, get_evaluation_for_evaluator,
    can_evaluator_access_project, save_draft, submit_evaluation
)
from modules.scoring_engine import calculate_awarded_points, _round2
from models import EvaluatorAssignment, Project, ProjectStudent, Evaluation
from config import RATING_OPTIONS, TOTAL_MARKS

init_db()
page_setup("Evaluator Portal", icon="📝")
user = require_role("Evaluator")
render_sidebar()

top_header("Evaluator Portal", "Review assigned projects and submit your 35-point evaluations.")

# Load assignments
with get_db() as db:
    assignments = db.execute(
        select(EvaluatorAssignment)
        .options(
            joinedload(EvaluatorAssignment.project).joinedload(Project.course),
            joinedload(EvaluatorAssignment.project).joinedload(Project.student_links).joinedload(ProjectStudent.student),
        )
        .where(EvaluatorAssignment.evaluator_id == user["id"])
        .order_by(EvaluatorAssignment.assigned_at.desc())
    ).unique().scalars().all()

# Load evaluator's evaluations
with get_db() as db:
    evals = db.execute(select(Evaluation).where(Evaluation.evaluator_id == user["id"])).scalars().all()
    eval_by_project = {e.project_id: e for e in evals}

assigned = len(assignments)
submitted_count = sum(1 for a in assignments if eval_by_project.get(a.project_id) and eval_by_project[a.project_id].status == "Submitted")
draft_count = sum(1 for a in assignments if eval_by_project.get(a.project_id) and eval_by_project[a.project_id].status == "Draft")
pending_count = assigned - submitted_count

c1, c2, c3, c4 = st.columns(4)
with c1: kpi_card("Assigned Projects", assigned, "blue")
with c2: kpi_card("Pending Evaluations", pending_count, "amber")
with c3: kpi_card("Draft Evaluations", draft_count, "slate")
with c4: kpi_card("Completed Evaluations", submitted_count, "teal")

st.divider()

# Build assignment table
rows = []
for a in assignments:
    p = a.project
    ev = eval_by_project.get(p.id)
    status = ev.status if ev else "Not Started"
    score = f"{float(ev.total_score):.2f} / {TOTAL_MARKS}" if ev and ev.status in ("Draft", "Submitted") else "-"
    rows.append({
        "project_id": p.id,
        "Project Title": p.project_title,
        "Course": f"{p.course.course_code} - {p.course.course_name}" if p.course else "",
        "Group": p.group_number or "-",
        "Students": ", ".join([ps.student.student_name for ps in p.student_links]) or "-",
        "Assigned Date": a.assigned_at.date().isoformat() if a.assigned_at else "",
        "Status": status,
        "Score": score,
    })

st.subheader("My Assigned Projects")
if rows:
    st.dataframe(pd.DataFrame([{k:v for k,v in r.items() if k != "project_id"} for r in rows]), use_container_width=True, hide_index=True)
else:
    st.info("No projects have been assigned to you yet.")

# Project selection
project_options = {f"{r['Project Title']} ({r['Course']}) - [{r['Status']}]": r["project_id"] for r in rows}
if not project_options:
    st.stop()

st.divider()
st.subheader("Evaluate Project")
selected_label = st.selectbox("Select an assigned project to evaluate", list(project_options.keys()), key="eval_project_select")
project_id = project_options[selected_label]

# Verify access (defense in depth)
with get_db() as db:
    if not can_evaluator_access_project(db, project_id, user["id"]):
        st.error("You do not have access to this project.")
        st.stop()
    project = db.execute(
        select(Project).options(
            joinedload(Project.course),
            joinedload(Project.student_links).joinedload(ProjectStudent.student),
        ).where(Project.id == project_id)
    ).unique().scalar_one_or_none()
    if not project:
        st.error("Project not found.")
        st.stop()
    criteria = get_active_criteria_for_course(db, project.course_id)
    criteria_rows = get_criteria_rows(criteria)
    existing_eval = get_evaluation_for_evaluator(db, project_id, user["id"])

if not criteria_rows:
    st.error("No active evaluation criteria are configured for this course. Please contact the administrator.")
    st.stop()

# Load existing values
existing_scores = {}
existing_comments = {}
if existing_eval:
    for s in existing_eval.scores:
        existing_scores[s.criterion_id] = s.selected_rating
        existing_comments[s.criterion_id] = s.comments or ""

locked = bool(existing_eval and existing_eval.status == "Submitted")

# Project info
st.markdown("### Project Information")
info1, info2 = st.columns(2)
with info1:
    st.write(f"**Project Title:** {project.project_title}")
    st.write(f"**Course:** {project.course.course_code} - {project.course.course_name}")
    st.write(f"**Semester / Year:** {project.course.semester} / {project.course.academic_year}")
    st.write(f"**Group Number:** {project.group_number or '-'}")
with info2:
    st.write(f"**Students:** {', '.join([ps.student.student_name for ps in project.student_links]) or '-'}")
    st.write(f"**Category:** {project.project_category or '-'}")
    st.write(f"**Submission Date:** {project.submission_date.date().isoformat() if project.submission_date else '-'}")
    st.write(f"**Documentation:** {'Uploaded' if project.documentation_path else 'Not provided'}")
st.write(f"**Description:** {project.project_description or '-'}")
if project.documentation_path:
    st.caption(f"Documentation path (server): {project.documentation_path}")

if locked:
    st.success("This evaluation has been submitted and is locked. Contact the administrator if it needs to be reopened.")

st.markdown("### Evaluation Rubric (35 Points)")
st.caption("Select a rating for each criterion. Points are calculated automatically.")

ratings_selected = {}
comments_selected = {}
total_awarded = 0.0
total_max = 0.0

for idx, c in enumerate(criteria_rows, start=1):
    cid = c["id"]
    st.markdown(f"#### {idx}. {c['criterion_name']}")
    if c.get("description"):
        st.caption(c["description"])
    colA, colB, colC = st.columns([2, 1, 2])
    default_rating = existing_scores.get(cid)
    options = ["-- Select rating --"] + RATING_OPTIONS
    default_index = options.index(default_rating) if default_rating in options else 0
    with colA:
        rating = st.radio(
            f"Rating for {c['criterion_name']} (Max {c['maximum_points']:.0f} pts)",
            options=options,
            index=default_index,
            key=f"rating_{project_id}_{cid}_{user['id']}",
            horizontal=True,
            disabled=locked,
        )
    chosen = None if rating == "-- Select rating --" else rating
    ratings_selected[cid] = chosen
    awarded = calculate_awarded_points(c["maximum_points"], chosen) if chosen else 0.0
    total_awarded += awarded
    total_max += float(c["maximum_points"])
    with colB:
        st.metric("Awarded", f"{awarded:.2f} / {float(c['maximum_points']):.2f}")
    with colC:
        comment = st.text_area(
            f"Comments (optional) - {c['criterion_name']}",
            value=existing_comments.get(cid, ""),
            key=f"comment_{project_id}_{cid}_{user['id']}",
            disabled=locked,
            height=80,
        )
        comments_selected[cid] = comment
    st.divider()

total_awarded = _round2(total_awarded)
total_max = _round2(total_max)
percentage = _round2((total_awarded / total_max) * 100) if total_max > 0 else 0.0

# Summary
st.markdown("### Score Summary")
summary_rows = []
for c in criteria_rows:
    cid = c["id"]
    chosen = ratings_selected.get(cid)
    awarded = calculate_awarded_points(c["maximum_points"], chosen) if chosen else 0.0
    summary_rows.append({
        "Criterion": c["criterion_name"],
        "Rating": chosen or "Not selected",
        "Awarded": f"{awarded:.2f}",
        "Maximum": f"{float(c['maximum_points']):.2f}",
    })
summary_rows.append({"Criterion": "TOTAL", "Rating": "", "Awarded": f"{total_awarded:.2f}", "Maximum": f"{total_max:.2f}"})
st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

st.markdown(
    f"""
    <div class='score-banner'>
      <div class='big'>PROJECT SCORE: {total_awarded:.2f} / {total_max:.2f}</div>
      <div style='font-size:1.1rem; color:#0F766E; font-weight:700;'>PERCENTAGE: {percentage:.2f}%</div>
    </div>
    """,
    unsafe_allow_html=True,
)

st.markdown("### Overall Feedback")
fb1, fb2 = st.columns(2)
with fb1:
    overall_comments = st.text_area("Overall Comments", value=(existing_eval.overall_comments or "") if existing_eval else "", disabled=locked, key=f"overall_{project_id}")
    strengths = st.text_area("Project Strengths", value=(existing_eval.strengths or "") if existing_eval else "", disabled=locked, key=f"strengths_{project_id}")
with fb2:
    areas = st.text_area("Areas for Improvement", value=(existing_eval.areas_for_improvement or "") if existing_eval else "", disabled=locked, key=f"areas_{project_id}")
    recommendations = st.text_area("Recommendations", value=(existing_eval.recommendations or "") if existing_eval else "", disabled=locked, key=f"reco_{project_id}")

feedback = {
    "overall_comments": overall_comments,
    "strengths": strengths,
    "areas_for_improvement": areas,
    "recommendations": recommendations,
}

if not locked:
    b1, b2, b3 = st.columns([1,1,1])
    with b1:
        if st.button("Save as Draft", use_container_width=True):
            try:
                save_draft(project_id, user["id"], ratings_selected, comments_selected, feedback, user["id"])
                st.success("Draft saved.")
                st.rerun()
            except Exception as e:
                st.error(str(e))
    with b2:
        confirm = st.checkbox("I confirm final submission (locked after submit)", key=f"confirm_submit_{project_id}")
    with b3:
        if st.button("Submit Final Evaluation", type="primary", use_container_width=True, disabled=not confirm):
            try:
                _, total = submit_evaluation(project_id, user["id"], ratings_selected, comments_selected, feedback, user["id"])
                st.success(f"Evaluation submitted successfully. Final score: {total:.2f} / {TOTAL_MARKS:.2f}")
                st.rerun()
            except Exception as e:
                st.error(str(e))
    st.caption("Drafts can be edited later. Final submissions are locked and require administrator action to reopen.")
else:
    st.info("No actions available because this evaluation is already submitted.")
