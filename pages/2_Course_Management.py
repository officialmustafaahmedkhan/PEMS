import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
from database import init_db, get_db
from auth import require_role
from modules.ui import page_setup, top_header
from modules.nav import render_sidebar
from modules.course_service import list_courses, create_course, update_course, set_course_archived, get_course_criteria, save_course_rubric
from models import Course
from config import TOTAL_MARKS, DEFAULT_CRITERIA

init_db()
page_setup("Course Management", icon="📚")
user = require_role("Administrator")
render_sidebar()

top_header("Course Management", "Create course offerings and configure the 35-point evaluation rubric.")

# Load courses
courses = list_courses(include_archived=True)
course_map = {f"{c.course_code} - {c.course_name} ({c.semester} {c.academic_year}) [{'Archived' if c.is_archived else 'Active'}]": c for c in courses}

tab1, tab2, tab3 = st.tabs(["Courses", "Add / Edit Course", "Rubric Configuration"])

with tab1:
    st.subheader("All Courses")
    if courses:
        df = pd.DataFrame([{
            "ID": c.id,
            "Code": c.course_code,
            "Name": c.course_name,
            "Department": c.department or "",
            "Semester": c.semester,
            "Academic Year": c.academic_year,
            "Total Marks": c.total_marks,
            "Archived": "Yes" if c.is_archived else "No",
        } for c in courses])
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.info("No courses found. Add a course to get started.")

    if courses:
        st.markdown("#### Archive / Unarchive")
        sel = st.selectbox("Select course", list(course_map.keys()), key="archive_sel")
        c = course_map[sel]
        col1, col2 = st.columns(2)
        if col1.button("Archive Course", disabled=c.is_archived, use_container_width=True):
            try:
                set_course_archived(c.id, True, user["id"])
                st.success("Course archived.")
                st.rerun()
            except Exception as e:
                st.error(str(e))
        if col2.button("Unarchive Course", disabled=not c.is_archived, use_container_width=True):
            try:
                set_course_archived(c.id, False, user["id"])
                st.success("Course unarchived.")
                st.rerun()
            except Exception as e:
                st.error(str(e))

with tab2:
    st.subheader("Add or Edit Course")
    mode = st.radio("Mode", ["Add New Course", "Edit Existing Course"], horizontal=True)
    edit_course = None
    if mode == "Edit Existing Course":
        if not courses:
            st.info("No courses available to edit.")
        else:
            sel = st.selectbox("Course to edit", list(course_map.keys()), key="edit_course_sel")
            edit_course = course_map[sel]

    with st.form("course_form"):
        course_code = st.text_input("Course Code *", value=edit_course.course_code if edit_course else "")
        course_name = st.text_input("Course Name *", value=edit_course.course_name if edit_course else "")
        department = st.text_input("Department", value=edit_course.department if edit_course and edit_course.department else "")
        semester = st.text_input("Semester *", value=edit_course.semester if edit_course else "", placeholder="e.g., Fall / Spring / Semester 1")
        academic_year = st.text_input("Academic Year *", value=edit_course.academic_year if edit_course else "", placeholder="e.g., 2025-2026")
        st.caption(f"Total project marks are fixed at {TOTAL_MARKS}.")
        submitted = st.form_submit_button("Save Course", type="primary")
    if submitted:
        data = {
            "course_code": course_code,
            "course_name": course_name,
            "department": department,
            "semester": semester,
            "academic_year": academic_year,
        }
        try:
            if mode == "Add New Course":
                create_course(data, user["id"])
                st.success("Course created with the default 35-point rubric.")
            else:
                if not edit_course:
                    st.error("Select a course to edit.")
                else:
                    update_course(edit_course.id, data, user["id"])
                    st.success("Course updated.")
            st.rerun()
        except Exception as e:
            st.error(str(e))

with tab3:
    st.subheader("Rubric Configuration")
    st.caption("The total maximum points across all active criteria must equal exactly 35. Rubrics are locked after submitted evaluations exist to preserve historical records.")
    active_courses = [c for c in courses if not c.is_archived]
    if not active_courses:
        st.info("No active courses available.")
    else:
        rmap = {f"{c.course_code} - {c.course_name} ({c.semester} {c.academic_year})": c for c in active_courses}
        sel = st.selectbox("Select course for rubric", list(rmap.keys()), key="rubric_course_sel")
        course = rmap[sel]
        criteria = get_course_criteria(course.id, include_inactive=False)
        base_rows = []
        if criteria:
            for c in criteria:
                base_rows.append({
                    "criterion_name": c.criterion_name,
                    "description": c.description or "",
                    "maximum_points": float(c.maximum_points),
                    "display_order": int(c.display_order),
                    "is_active": bool(c.is_active),
                })
        else:
            for name_c, desc, pts, order in DEFAULT_CRITERIA:
                base_rows.append({"criterion_name": name_c, "description": desc, "maximum_points": float(pts), "display_order": order, "is_active": True})

        edited = st.data_editor(
            pd.DataFrame(base_rows),
            use_container_width=True,
            num_rows="dynamic",
            key=f"rubric_editor_{course.id}",
            column_config={
                "criterion_name": st.column_config.TextColumn("Criterion Name", required=True),
                "description": st.column_config.TextColumn("Description"),
                "maximum_points": st.column_config.NumberColumn("Maximum Points", min_value=0.0, max_value=35.0, step=0.5, required=True),
                "display_order": st.column_config.NumberColumn("Display Order", min_value=1, step=1, required=True),
                "is_active": st.column_config.CheckboxColumn("Active", default=True),
            },
        )
        total = float(pd.to_numeric(edited["maximum_points"], errors="coerce").fillna(0).sum()) if not edited.empty else 0.0
        active_total = float(pd.to_numeric(edited.loc[edited["is_active"] == True, "maximum_points"], errors="coerce").fillna(0).sum()) if not edited.empty else 0.0
        c1, c2, c3 = st.columns(3)
        c1.metric("Active Criteria Total", f"{active_total:.2f} / {TOTAL_MARKS}")
        c2.metric("Remaining", f"{(TOTAL_MARKS - active_total):.2f}")
        c3.metric("Status", "Valid" if abs(active_total - TOTAL_MARKS) < 0.01 else "Invalid")

        if abs(active_total - TOTAL_MARKS) > 0.01:
            st.error(f"Active rubric total must equal exactly {TOTAL_MARKS} points before saving.")
        else:
            st.success("Rubric total is valid.")

        if st.button("Save Rubric", type="primary", disabled=abs(active_total - TOTAL_MARKS) > 0.01):
            items = []
            for _, row in edited.iterrows():
                items.append({
                    "criterion_name": row.get("criterion_name"),
                    "description": row.get("description"),
                    "maximum_points": row.get("maximum_points"),
                    "display_order": row.get("display_order"),
                    "is_active": bool(row.get("is_active", True)),
                })
            try:
                # pass existing IDs positionally? no, we didn't keep IDs. save_course_rubric treats missing IDs as new.
                # But we need to handle update vs create carefully. Our service blocks when referenced; for fresh courses it's fine.
                save_course_rubric(course.id, items, user["id"])
                st.success("Rubric saved.")
                st.rerun()
            except Exception as e:
                st.error(str(e))
