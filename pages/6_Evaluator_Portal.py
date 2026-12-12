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

top_header("Evaluator Portal", "Review assigned projects and submit your 35-point evaluations (per group member).")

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

# status per project: based on member evaluations
project_status = {}
for a in assignments:
    p = a.project
    members = p.student_links
    member_ids = [ps.student_id for ps in members] or [None]
    proj_evals = [e for e in evals if e.project_id == p.id]
    submitted = sum(1 for e in proj_evals if e.status == "Submitted")
    drafts = sum(1 for e in proj_evals if e.status == "Draft")
    total_needed = len(member_ids)
    if submitted >= total_needed and total_needed > 0:
        project_status[p.id] = "Completed"
    elif submitted > 0 or drafts > 0:
        project_status[p.id] = "In Progress"
    else:
        project_status[p.id] = "Not Started"

assigned = len(assignments)
submitted_count = sum(1 for a in assignments if project_status.get(a.project_id) == "Completed")
draft_count = sum(1 for a in assignments if project_status.get(a.project_id) == "In Progress")
pending_count = assigned - submitted_count

c1, c2, c3, c4 = st.columns(4)
with c1: kpi_card("Assigned Projects", assigned, "blue")
with c2: kpi_card("Pending Evaluations", pending_count, "amber")
with c3: kpi_card("In Progress", draft_count, "slate")
with c4: kpi_card("Completed Evaluations", submitted_count, "teal")

st.divider()

rows = []
for a in assignments:
    p = a.project
    status = project_status.get(p.id, "Not Started")
    rows.append({
        "project_id": p.id,
        "Project Title": p.project_title,
        "Course": f"{p.course.course_code} - {p.course.course_name}" if p.course else "",
        "Group": p.group_number or "-",
        "Members": ", ".join([ps.student.student_name for ps in p.student_links]) or "-",
        "Assigned Date": a.assigned_at.date().isoformat() if a.assigned_at else "",
        "Status": status,
    })

st.subheader("My Assigned Projects")
if rows:
    st.dataframe(pd.DataFrame([{k:v for k,v in r.items() if k != "project_id"} for r in rows]), use_container_width=True, hide_index=True)
else:
    st.info("No projects have been assigned to you yet.")

project_options = {f"{r['Project Title']} ({r['Course']}) - [{r['Status']}]": r["project_id"] for r in rows}
if not project_options:
    st.stop()

st.divider()
st.subheader("Evaluate Project (Per Member)")
selected_label = st.selectbox("Select an assigned project to evaluate", list(project_options.keys()), key="eval_project_select")
project_id = project_options[selected_label]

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

if not criteria_rows:
    st.error("No active evaluation criteria are configured for this course. Please contact the administrator.")
    st.stop()

members = [ps.student for ps in project.student_links]
if not members:
    st.warning("This project has no group members added. Ask the administrator to add students to the project before individual evaluation.")
    st.stop()

st.markdown("### Project Information")
info1, info2 = st.columns(2)
with info1:
    st.write(f"**Project Title:** {project.project_title}")
    st.write(f"**Course:** {project.course.course_code} - {project.course.course_name}")
    st.write(f"**Semester / Year:** {project.course.semester} / {project.course.academic_year}")
    st.write(f"**Group Number:** {project.group_number or '-'}")
with info2:
    st.write(f"**Members:** {', '.join([m.student_name for m in members])}")
    st.write(f"**Category:** {project.project_category or '-'}")
    st.write(f"**Submission Date:** {project.submission_date.date().isoformat() if project.submission_date else '-'}")
st.write(f"**Description:** {project.project_description or '-'}")

st.markdown("### Evaluation Matrix (Per Member)")
st.caption("Rate each criterion for each group member. Points are calculated automatically.")

# Load existing evaluations per member
existing_by_student = {}
with get_db() as db:
    for m in members:
        ev = get_evaluation_for_evaluator(db, project_id, user["id"], student_id=m.id)
        if ev:
            existing_by_student[m.id] = ev

# Build matrix inputs
member_ratings = {m.id: {} for m in members}
member_comments = {m.id: {} for m in members}

# Header row
header_cols = st.columns([2] + [1.2]*len(members))
header_cols[0].markdown("**Criteria (Max Points)**")
for i, m in enumerate(members):
    ev = existing_by_student.get(m.id)
    status_txt = f" ({ev.status})" if ev else " (Not Started)"
    header_cols[i+1].markdown(f"**{m.student_name}**{status_txt}")

for c in criteria_rows:
    cid = c["id"]
    cols = st.columns([2] + [1.2]*len(members))
    cols[0].markdown(f"**{c['criterion_name']}**  \n<span style='color:#64748B;font-size:0.85rem'>Max: {float(c['maximum_points']):.2f} pts</span>", unsafe_allow_html=True)
    for i, m in enumerate(members):
        ev = existing_by_student.get(m.id)
        default_rating = None
        if ev:
            for s in ev.scores:
                if s.criterion_id == cid:
                    default_rating = s.selected_rating
                    break
        options = ["-- Select --"] + RATING_OPTIONS
        default_index = options.index(default_rating) if default_rating in options else 0
        locked = bool(ev and ev.status == "Submitted")
        rating = cols[i+1].selectbox(
            f"{c['criterion_name']} - {m.student_name}",
            options=options,
            index=default_index,
            key=f"r_{project_id}_{cid}_{m.id}_{user['id']}",
            disabled=locked,
            label_visibility="collapsed",
        )
        member_ratings[m.id][cid] = None if rating == "-- Select --" else rating

st.divider()
st.markdown("### Score Summary (Per Member)")
summary_cols = st.columns(len(members))
for i, m in enumerate(members):
    total_awarded = 0.0
    total_max = 0.0
    rows_sum = []
    for c in criteria_rows:
        rating = member_ratings[m.id].get(c["id"])
        awarded = calculate_awarded_points(c["maximum_points"], rating) if rating else 0.0
        total_awarded += awarded
        total_max += float(c["maximum_points"])
        rows_sum.append({"Criterion": c["criterion_name"], "Rating": rating or "-", "Awarded": f"{awarded:.2f}", "Max": f"{float(c['maximum_points']):.2f}"})
    total_awarded = _round2(total_awarded)
    total_max = _round2(total_max)
    pct = _round2((total_awarded/total_max)*100) if total_max else 0.0
    with summary_cols[i]:
        st.markdown(f"**{m.student_name}**")
        st.dataframe(pd.DataFrame(rows_sum), use_container_width=True, hide_index=True, height=320)
        st.markdown(f"**Total: {total_awarded:.2f} / {total_max:.2f}**  \nPercentage: {pct:.2f}%")

st.divider()
st.markdown("### Overall Feedback (Per Member)")
fb_cols = st.columns(len(members))
member_feedback = {}
for i, m in enumerate(members):
    ev = existing_by_student.get(m.id)
    locked = bool(ev and ev.status == "Submitted")
    with fb_cols[i]:
        st.markdown(f"**{m.student_name}** {'(Locked)' if locked else ''}")
        overall = st.text_area("Overall Comments", value=(ev.overall_comments or "") if ev else "", key=f"overall_{project_id}_{m.id}", disabled=locked)
        strengths = st.text_area("Strengths", value=(ev.strengths or "") if ev else "", key=f"strengths_{project_id}_{m.id}", disabled=locked)
        areas = st.text_area("Areas for Improvement", value=(ev.areas_for_improvement or "") if ev else "", key=f"areas_{project_id}_{m.id}", disabled=locked)
        reco = st.text_area("Recommendations", value=(ev.recommendations or "") if ev else "", key=f"reco_{project_id}_{m.id}", disabled=locked)
        member_feedback[m.id] = {
            "overall_comments": overall,
            "strengths": strengths,
            "areas_for_improvement": areas,
            "recommendations": reco,
        }

st.divider()
st.markdown("### Actions")
action_cols = st.columns(len(members))
for i, m in enumerate(members):
    ev = existing_by_student.get(m.id)
    locked = bool(ev and ev.status == "Submitted")
    with action_cols[i]:
        st.markdown(f"**{m.student_name}**")
        if locked:
            st.success("Submitted (locked)")
            continue
        if st.button(f"Save Draft - {m.student_name}", key=f"draft_{project_id}_{m.id}", use_container_width=True):
            try:
                save_draft(project_id, user["id"], member_ratings[m.id], {}, member_feedback[m.id], user["id"], student_id=m.id)
                st.success(f"Draft saved for {m.student_name}.")
                st.rerun()
            except Exception as e:
                st.error(str(e))
        confirm = st.checkbox(f"Confirm final submission ({m.student_name})", key=f"confirm_{project_id}_{m.id}")
        if st.button(f"Submit Final - {m.student_name}", key=f"submit_{project_id}_{m.id}", type="primary", use_container_width=True, disabled=not confirm):
            try:
                _, total = submit_evaluation(project_id, user["id"], member_ratings[m.id], {}, member_feedback[m.id], user["id"], student_id=m.id)
                st.success(f"Submitted for {m.student_name}. Score: {total:.2f}/{TOTAL_MARKS:.2f}")
                st.rerun()
            except Exception as e:
                st.error(str(e))

st.caption("Each group member is evaluated individually. Drafts can be edited; final submissions are locked.")
