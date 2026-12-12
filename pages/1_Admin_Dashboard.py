import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
import plotly.express as px
from sqlalchemy import select, func
from database import init_db, get_db
from models import Course, Project, Student, User, EvaluatorAssignment, Evaluation
from auth import require_role
from modules.ui import page_setup, top_header, kpi_card
from modules.nav import render_sidebar
from config import TOTAL_MARKS

init_db()
page_setup("Admin Dashboard", icon="📊")
user = require_role("Administrator")
render_sidebar()

top_header("Administrator Dashboard", "Monitor courses, projects, evaluator workload, and evaluation progress.")

with get_db() as db:
    courses = db.execute(select(Course)).scalars().all()
    projects = db.execute(select(Project)).scalars().all()
    students = db.execute(select(Student)).scalars().all()
    evaluators = db.execute(select(User).where(User.role == "Evaluator")).scalars().all()
    assignments = db.execute(select(EvaluatorAssignment)).scalars().all()
    evaluations = db.execute(select(Evaluation)).scalars().all()

# Build dataframes
course_df = pd.DataFrame([{"course_id": c.id, "course_code": c.course_code, "course_name": c.course_name,
                           "semester": c.semester, "academic_year": c.academic_year, "department": c.department or "",
                           "label": f"{c.course_code} - {c.course_name} ({c.semester} {c.academic_year})"} for c in courses])
proj_df = pd.DataFrame([{"project_id": p.id, "project_title": p.project_title, "course_id": p.course_id} for p in projects])
assign_df = pd.DataFrame([{"project_id": a.project_id, "evaluator_id": a.evaluator_id} for a in assignments])
eval_df = pd.DataFrame([{"project_id": e.project_id, "evaluator_id": e.evaluator_id, "status": e.status, "total_score": float(e.total_score or 0)} for e in evaluations])
user_df = pd.DataFrame([{"evaluator_id": u.id, "evaluator_name": u.full_name} for u in evaluators])

if not course_df.empty:
    proj_df = proj_df.merge(course_df[["course_id","label","course_code","academic_year","semester","department"]], on="course_id", how="left") if not proj_df.empty else proj_df
if not eval_df.empty and not proj_df.empty:
    eval_df = eval_df.merge(proj_df[["project_id","course_id","project_title","label","academic_year","semester","department"]], on="project_id", how="left")
if not assign_df.empty and not proj_df.empty:
    assign_df = assign_df.merge(proj_df[["project_id","course_id","project_title","label","academic_year","semester","department"]], on="project_id", how="left")
if not eval_df.empty and not user_df.empty:
    eval_df = eval_df.merge(user_df, on="evaluator_id", how="left")
if not assign_df.empty and not user_df.empty:
    assign_df = assign_df.merge(user_df, on="evaluator_id", how="left")

# Filters
with st.expander("Filters", expanded=True):
    f1, f2, f3, f4, f5 = st.columns(5)
    years = sorted(course_df["academic_year"].dropna().unique().tolist()) if not course_df.empty else []
    semesters = sorted(course_df["semester"].dropna().unique().tolist()) if not course_df.empty else []
    depts = sorted([d for d in course_df["department"].dropna().unique().tolist() if d]) if not course_df.empty else []
    year = f1.selectbox("Academic Year", ["All"] + years)
    sem = f2.selectbox("Semester", ["All"] + semesters)
    dept = f3.selectbox("Department", ["All"] + depts)
    course_options = ["All"] + (sorted(course_df["label"].dropna().unique().tolist()) if not course_df.empty else [])
    course_sel = f4.selectbox("Course", course_options)
    status_sel = f5.selectbox("Evaluation Status", ["All", "Submitted", "Draft", "Pending"])

def apply_filters(df, has_status=False):
    if df.empty:
        return df
    out = df.copy()
    if year != "All" and "academic_year" in out.columns:
        out = out[out["academic_year"] == year]
    if sem != "All" and "semester" in out.columns:
        out = out[out["semester"] == sem]
    if dept != "All" and "department" in out.columns:
        out = out[out["department"] == dept]
    if course_sel != "All" and "label" in out.columns:
        out = out[out["label"] == course_sel]
    if has_status and status_sel != "All" and "status" in out.columns:
        out = out[out["status"] == status_sel]
    return out

f_proj = apply_filters(proj_df)
f_assign = apply_filters(assign_df)
f_eval = apply_filters(eval_df, has_status=True)

# Pending = assignments without submitted evaluation (within filters)
submitted_keys = set()
if not eval_df.empty:
    sub_all = apply_filters(eval_df[eval_df["status"] == "Submitted"].copy())
    submitted_keys = set(zip(sub_all["project_id"], sub_all["evaluator_id"]))
assign_keys = set(zip(f_assign["project_id"], f_assign["evaluator_id"])) if not f_assign.empty else set()
pending_count = len([k for k in assign_keys if k not in submitted_keys])
completed_count = len(f_eval[f_eval["status"] == "Submitted"]) if not f_eval.empty else 0
draft_count = len(f_eval[f_eval["status"] == "Draft"]) if not f_eval.empty else 0
if status_sel == "Pending":
    # show only pending metric context
    completed_display = 0
else:
    completed_display = completed_count

# KPI cards
c1, c2, c3, c4, c5, c6, c7 = st.columns(7)
with c1: kpi_card("Courses", len(f_proj["course_id"].unique()) if not f_proj.empty else (0 if course_sel != "All" or year!="All" or sem!="All" or dept!="All" else len(courses)), "teal")
with c2: kpi_card("Projects", f_proj["project_id"].nunique() if not f_proj.empty else 0, "blue")
with c3: kpi_card("Students", len(students), "slate")
with c4: kpi_card("Evaluators", len(evaluators), "teal")
with c5: kpi_card("Assigned", len(f_assign), "blue")
with c6: kpi_card("Completed", completed_count, "teal")
with c7: kpi_card("Pending", pending_count, "amber")

st.divider()

# Charts
left, right = st.columns(2)

# Course-wise evaluation progress
with left:
    st.subheader("Course-wise Evaluation Progress")
    if not f_assign.empty:
        prog = f_assign.copy()
        prog["key"] = list(zip(prog["project_id"], prog["evaluator_id"]))
        prog["completed"] = prog["key"].isin(submitted_keys)
        agg = prog.groupby("label", dropna=False).agg(Assigned=("key", "count"), Completed=("completed", "sum")).reset_index()
        agg["Pending"] = agg["Assigned"] - agg["Completed"]
        m = agg.melt(id_vars="label", value_vars=["Completed", "Pending"], var_name="Status", value_name="Count")
        fig = px.bar(m, x="label", y="Count", color="Status", barmode="stack",
                     color_discrete_map={"Completed":"#0F766E","Pending":"#F59E0B"})
        fig.update_layout(xaxis_title="Course", yaxis_title="Evaluations", margin=dict(t=10,b=10))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No assignment data available for the selected filters.")

# Course-wise average project scores
with right:
    st.subheader("Course-wise Average Project Scores")
    sub_eval = apply_filters(eval_df[eval_df["status"] == "Submitted"].copy()) if not eval_df.empty else pd.DataFrame()
    if not sub_eval.empty:
        # average per project then per course
        proj_avg = sub_eval.groupby(["project_id","label"], dropna=False)["total_score"].mean().reset_index()
        course_avg = proj_avg.groupby("label", dropna=False)["total_score"].mean().reset_index()
        course_avg["total_score"] = course_avg["total_score"].round(2)
        fig = px.bar(course_avg, x="label", y="total_score", color_discrete_sequence=["#2563EB"])
        fig.update_layout(xaxis_title="Course", yaxis_title="Average Score (/35)", yaxis_range=[0, TOTAL_MARKS], margin=dict(t=10,b=10))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No submitted evaluations available for the selected filters.")

left2, right2 = st.columns(2)

# Project-wise average score comparison
with left2:
    st.subheader("Project-wise Average Score Comparison")
    sub_eval = apply_filters(eval_df[eval_df["status"] == "Submitted"].copy()) if not eval_df.empty else pd.DataFrame()
    if not sub_eval.empty:
        pavg = sub_eval.groupby(["project_id","project_title"], dropna=False)["total_score"].mean().reset_index()
        pavg["total_score"] = pavg["total_score"].round(2)
        pavg = pavg.sort_values("total_score", ascending=False).head(15)
        fig = px.bar(pavg, x="project_title", y="total_score", color_discrete_sequence=["#0F766E"])
        fig.update_layout(xaxis_title="Project", yaxis_title="Average Score (/35)", yaxis_range=[0, TOTAL_MARKS], margin=dict(t=10,b=10))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No submitted evaluations available.")

# Evaluator-wise completion
with right2:
    st.subheader("Evaluator-wise Evaluation Completion")
    if not f_assign.empty:
        comp = f_assign.copy()
        comp["key"] = list(zip(comp["project_id"], comp["evaluator_id"]))
        comp["completed"] = comp["key"].isin(submitted_keys)
        eagg = comp.groupby("evaluator_name", dropna=False).agg(Assigned=("key","count"), Completed=("completed","sum")).reset_index()
        eagg["Pending"] = eagg["Assigned"] - eagg["Completed"]
        m = eagg.melt(id_vars="evaluator_name", value_vars=["Completed","Pending"], var_name="Status", value_name="Count")
        fig = px.bar(m, x="evaluator_name", y="Count", color="Status", barmode="stack",
                     color_discrete_map={"Completed":"#0F766E","Pending":"#F59E0B"})
        fig.update_layout(xaxis_title="Evaluator", yaxis_title="Evaluations", margin=dict(t=10,b=10))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No evaluator assignment data available.")

left3, right3 = st.columns(2)

# Score distribution
with left3:
    st.subheader("Score Distribution (Submitted)")
    sub_eval = apply_filters(eval_df[eval_df["status"] == "Submitted"].copy()) if not eval_df.empty else pd.DataFrame()
    if not sub_eval.empty:
        fig = px.histogram(sub_eval, x="total_score", nbins=10, color_discrete_sequence=["#2563EB"])
        fig.update_layout(xaxis_title="Total Score (/35)", yaxis_title="Number of Evaluations", margin=dict(t=10,b=10))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No submitted evaluations available.")

# Pending vs completed
with right3:
    st.subheader("Pending vs Completed Evaluations")
    pie_df = pd.DataFrame({"Status": ["Completed", "Pending"], "Count": [completed_count, pending_count]})
    if pie_df["Count"].sum() > 0:
        fig = px.pie(pie_df, names="Status", values="Count", color="Status",
                     color_discrete_map={"Completed":"#0F766E","Pending":"#F59E0B"}, hole=0.45)
        fig.update_layout(margin=dict(t=10,b=10))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No evaluation assignment data available.")
