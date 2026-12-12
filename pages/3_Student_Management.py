import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
from database import init_db
from auth import require_role
from modules.ui import page_setup, top_header
from modules.nav import render_sidebar
from modules.student_service import list_students, create_student, update_student, delete_student, import_students_from_excel

init_db()
page_setup("Student Management", icon="🧑‍🎓")
user = require_role("Administrator")
render_sidebar()

top_header("Student Management", "Register students individually or import them in bulk.")

students = list_students()
student_map = {f"{s.registration_number} - {s.student_name}": s for s in students}

tab1, tab2, tab3 = st.tabs(["Students", "Add / Edit Student", "Bulk Import"])

with tab1:
    st.subheader("Registered Students")
    search = st.text_input("Search by registration number, name, department, or email")
    rows = []
    for s in students:
        blob = f"{s.registration_number} {s.student_name} {s.email or ''} {s.department or ''}".lower()
        if search and search.lower() not in blob:
            continue
        rows.append({
            "ID": s.id,
            "Registration Number": s.registration_number,
            "Student Name": s.student_name,
            "Email": s.email or "",
            "Department": s.department or "",
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    st.caption(f"Showing {len(rows)} of {len(students)} student(s).")

    if students:
        st.markdown("#### Delete Student")
        sel = st.selectbox("Select student to delete", [""] + list(student_map.keys()), key="del_student_sel")
        if sel:
            st.warning("Students assigned to projects cannot be deleted.")
            if st.button("Delete Selected Student", type="secondary"):
                try:
                    delete_student(student_map[sel].id, user["id"])
                    st.success("Student deleted.")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))

with tab2:
    st.subheader("Add or Edit Student")
    mode = st.radio("Mode", ["Add New Student", "Edit Existing Student"], horizontal=True)
    edit_s = None
    if mode == "Edit Existing Student":
        if not students:
            st.info("No students available to edit.")
        else:
            sel = st.selectbox("Student to edit", list(student_map.keys()), key="edit_student_sel")
            edit_s = student_map[sel]
    with st.form("student_form"):
        reg = st.text_input("Registration Number *", value=edit_s.registration_number if edit_s else "")
        name = st.text_input("Full Name *", value=edit_s.student_name if edit_s else "")
        email = st.text_input("Email", value=edit_s.email if edit_s and edit_s.email else "")
        dept = st.text_input("Department", value=edit_s.department if edit_s and edit_s.department else "")
        submitted = st.form_submit_button("Save Student", type="primary")
    if submitted:
        data = {"registration_number": reg, "student_name": name, "email": email, "department": dept}
        try:
            if mode == "Add New Student":
                create_student(data, user["id"])
                st.success("Student created.")
            else:
                if not edit_s:
                    st.error("Select a student to edit.")
                else:
                    update_student(edit_s.id, data, user["id"])
                    st.success("Student updated.")
            st.rerun()
        except Exception as e:
            st.error(str(e))

with tab3:
    st.subheader("Bulk Import Students")
    st.write("Upload an Excel file with columns: **Registration Number**, **Student Name**, **Email** (optional), **Department** (optional).")
    sample = pd.DataFrame([
        {"Registration Number": "2025-CS-001", "Student Name": "Ayesha Khan", "Email": "ayesha@example.edu", "Department": "Computer Science"},
        {"Registration Number": "2025-CS-002", "Student Name": "Ali Raza", "Email": "ali@example.edu", "Department": "Computer Science"},
    ])
    st.download_button("Download Sample Template", data=sample.to_csv(index=False).encode("utf-8"), file_name="student_import_template.csv", mime="text/csv")
    file = st.file_uploader("Upload Excel (.xlsx)", type=["xlsx"])
    if file is not None:
        if st.button("Import Students", type="primary"):
            try:
                result = import_students_from_excel(file.getvalue(), user["id"])
                st.success(f"Import complete. Created: {result['created']}. Skipped: {len(result['skipped'])}.")
                if result["skipped"]:
                    st.warning("Skipped rows:\n- " + "\n- ".join(result["skipped"][:50]))
                st.rerun()
            except Exception as e:
                st.error(str(e))
