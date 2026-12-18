import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
from datetime import datetime
from database import init_db
from auth import require_role
from modules.ui import page_setup, top_header
from modules.nav import render_sidebar
from modules.project_service import list_projects, create_project, update_project, delete_project, import_projects_from_excel
from modules.course_service import list_courses
from modules.student_service import list_students
from modules.evaluator_service import list_evaluators

init_db()
page_setup("Project Management", icon="📁")
user = require_role("Administrator")
render_sidebar()

top_header("Project Management", "Create projects, assign students and evaluators, and manage documentation.")

courses = list_courses(include_archived=False)
students = list_students()
evaluators = list_evaluators(active_only=False)
projects = list_projects()

course_map = {f"{c.course_code} - {c.course_name} ({c.semester} {c.academic_year})": c for c in courses}
course_map_all = {c.id: f"{c.course_code} - {c.course_name}" for c in list_courses(include_archived=True)}
student_options = {f"{s.registration_number} - {s.student_name}": s.id for s in students}
evaluator_options = {f"{e.full_name} ({e.email})": e.id for e in evaluators if e.is_active}

tab1, tab2, tab3 = st.tabs(["Projects", "Add / Edit Project", "Bulk Import"])

with tab1:
    st.subheader("All Projects")
    # Filters
    f1, f2, f3 = st.columns(3)
    course_filter = f1.selectbox("Filter by Course", ["All"] + list(course_map.keys()), key="proj_course_filter")
    status_search = f2.text_input("Search project title / group / student")
    sort_by = f3.selectbox("Sort by", ["Newest", "Title", "Course"])
    rows = []
    for p in projects:
        course_label = course_map_all.get(p.course_id, str(p.course_id))
        if course_filter != "All":
            if p.course_id != course_map[course_filter].id:
                continue
        student_names = [ps.student.student_name for ps in p.student_links]
        evaluator_names = [a.evaluator.full_name for a in p.assignments]
        blob = f"{p.project_title} {p.group_number or ''} {' '.join(student_names)} {course_label}".lower()
        if status_search and status_search.lower() not in blob:
            continue
        rows.append({
            "ID": p.id,
            "Project Title": p.project_title,
            "Course": course_label,
            "Group": p.group_number or "",
            "Students": ", ".join(student_names),
            "Evaluators": ", ".join(evaluator_names),
            "Submission Date": p.submission_date.date().isoformat() if p.submission_date else "",
            "Documentation": "Yes" if p.documentation_path else "No",
            "Created": p.created_at.date().isoformat() if p.created_at else "",
        })
    if sort_by == "Title":
        rows = sorted(rows, key=lambda x: x["Project Title"].lower())
    elif sort_by == "Course":
        rows = sorted(rows, key=lambda x: (x["Course"].lower(), x["Project Title"].lower()))
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    st.caption(f"Showing {len(rows)} project(s).")

    if projects:
        st.markdown("#### Delete Project")
        del_options = {f"#{p.id} - {p.project_title}": p.id for p in projects}
        sel = st.selectbox("Select project to delete", [""] + list(del_options.keys()), key="del_project_sel")
        if sel:
            st.warning("Projects with evaluation records cannot be deleted.")
            if st.button("Delete Selected Project"):
                try:
                    delete_project(del_options[sel], user["id"])
                    st.success("Project deleted.")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))

with tab2:
    st.subheader("Add or Edit Project")
    mode = st.radio("Mode", ["Add New Project", "Edit Existing Project"], horizontal=True)
    edit_project = None
    if mode == "Edit Existing Project":
        if not projects:
            st.info("No projects available to edit.")
        else:
            proj_options = {f"#{p.id} - {p.project_title}": p for p in projects}
            sel = st.selectbox("Project to edit", list(proj_options.keys()), key="edit_project_sel")
            edit_project = proj_options[sel]

    if not courses:
        st.warning("Create at least one active course before adding projects.")

    # Use a regular layout (file uploader outside form is more reliable across Streamlit versions)
    default_course_idx = 0
    if edit_project:
        for i, k in enumerate(course_map.keys()):
            if course_map[k].id == edit_project.course_id:
                default_course_idx = i
                break
    course_sel = st.selectbox("Course *", list(course_map.keys()) if course_map else ["No courses"], index=default_course_idx if course_map else 0)
    title = st.text_input("Project Title *", value=edit_project.project_title if edit_project else "")
    group_number = st.text_input("Group Number", value=edit_project.group_number if edit_project and edit_project.group_number else "")
    description = st.text_area("Project Description", value=edit_project.project_description if edit_project and edit_project.project_description else "")
    category = st.text_input("Project Category", value=edit_project.project_category if edit_project and edit_project.project_category else "", placeholder="e.g., AI, Web, IoT")
    sub_date = st.date_input("Submission Date", value=edit_project.submission_date.date() if edit_project and edit_project.submission_date else None)
    default_students = []
    default_evaluators = []
    if edit_project:
        default_students = [f"{ps.student.registration_number} - {ps.student.student_name}" for ps in edit_project.student_links if f"{ps.student.registration_number} - {ps.student.student_name}" in student_options]
        default_evaluators = [f"{a.evaluator.full_name} ({a.evaluator.email})" for a in edit_project.assignments if f"{a.evaluator.full_name} ({a.evaluator.email})" in evaluator_options]
    selected_students = st.multiselect("Assign Students (group members)", options=list(student_options.keys()), default=default_students)
    selected_evaluators = st.multiselect("Assign Evaluators", options=list(evaluator_options.keys()), default=default_evaluators)
    doc_file = st.file_uploader("Project Documentation (optional)", type=["pdf","doc","docx","ppt","pptx","zip","png","jpg","jpeg"])
    remove_doc = False
    if edit_project and edit_project.documentation_path:
        st.caption(f"Current document: {os.path.basename(str(edit_project.documentation_path))}")
        remove_doc = st.checkbox("Remove existing documentation")

    if st.button("Save Project", type="primary", disabled=not bool(course_map)):
        data = {
            "project_title": title,
            "course_id": course_map[course_sel].id if course_map else None,
            "group_number": group_number,
            "project_description": description,
            "project_category": category,
            "submission_date": sub_date,
        }
        student_ids = [student_options[k] for k in selected_students]
        evaluator_ids = [evaluator_options[k] for k in selected_evaluators]
        try:
            if mode == "Add New Project":
                create_project(data, student_ids, evaluator_ids, user["id"], documentation_file=doc_file)
                st.success("Project created.")
            else:
                if not edit_project:
                    st.error("Select a project to edit.")
                else:
                    update_project(edit_project.id, data, student_ids, evaluator_ids, user["id"], documentation_file=doc_file, remove_document=remove_doc)
                    st.success("Project updated.")
            st.rerun()
        except Exception as e:
            st.error(str(e))

with tab3:
    st.subheader("Bulk Import Projects")
    st.write("Upload an Excel file (.xlsx) to create multiple projects at once.")
    st.markdown("""
**Required columns:** `Project Title`, `Course Code`, `Semester`, `Academic Year`  
**Optional columns:** `Group Number`, `Student Registration Numbers`, `Project Description`, `Project Category`, `Submission Date`, `Evaluator Emails`

Notes:
- `Course Code + Semester + Academic Year` must match an existing course.
- `Student Registration Numbers` and `Evaluator Emails` can contain multiple values separated by commas or semicolons.
- `Submission Date` should be `YYYY-MM-DD` (or an Excel date).
""")
    sample = pd.DataFrame([
        {
            "Project Title": "Smart Energy Monitoring",
            "Course Code": "CS-401",
            "Semester": "Spring",
            "Academic Year": "2025-2026",
            "Group Number": "G-1",
            "Student Registration Numbers": "2025-CS-001;2025-CS-002",
            "Project Description": "IoT-based energy monitoring system.",
            "Project Category": "IoT",
            "Submission Date": "2026-04-30",
            "Evaluator Emails": "evaluator1@example.edu;evaluator2@example.edu",
        }
    ])
    st.download_button("Download Sample Template (CSV)", data=sample.to_csv(index=False).encode("utf-8"), file_name="project_import_template.csv", mime="text/csv")

    up = st.file_uploader("Upload Projects Excel (.xlsx)", type=["xlsx"], key="project_bulk_upload")
    if up is not None:
        if st.button("Import Projects", type="primary"):
            try:
                result = import_projects_from_excel(up.getvalue(), user["id"])
                st.success(f"Import complete. Created: {result['created']}. Skipped/notes: {len(result['skipped'])}.")
                if result["skipped"]:
                    st.warning("Details:\n- " + "\n- ".join(result["skipped"][:100]))
                st.rerun()
            except Exception as e:
                st.error(str(e))
