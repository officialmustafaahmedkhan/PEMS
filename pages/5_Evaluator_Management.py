import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
from database import init_db, get_db
from auth import require_role
from modules.ui import page_setup, top_header
from modules.nav import render_sidebar
from modules.evaluator_service import list_evaluators, create_evaluator, update_user, set_user_active, get_evaluator_completion_stats
from modules.project_service import list_projects
from models import EvaluatorAssignment, User, Project
from sqlalchemy import select

init_db()
page_setup("Evaluator Management", icon="👩‍🏫")
user = require_role("Administrator")
render_sidebar()

top_header("Evaluator Management", "Manage evaluator accounts, assignments, and completion progress.")

evaluators = list_evaluators(active_only=False)
projects = list_projects()
ev_map = {f"{e.full_name} ({e.email})": e for e in evaluators}

tab1, tab2, tab3 = st.tabs(["Evaluators", "Add / Edit Evaluator", "Assignments Overview"])

with tab1:
    st.subheader("Evaluator Accounts")
    rows = []
    for e in evaluators:
        stats = get_evaluator_completion_stats(e.id)
        pct = round((stats["submitted"] / stats["assigned"]) * 100, 2) if stats["assigned"] else 0.0
        rows.append({
            "ID": e.id,
            "Name": e.full_name,
            "Email": e.email,
            "Department": e.department or "",
            "Designation": e.designation or "",
            "Active": "Yes" if e.is_active else "No",
            "Assigned": stats["assigned"],
            "Completed": stats["submitted"],
            "Pending": stats["pending"],
            "Completion %": pct,
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    if evaluators:
        st.markdown("#### Activate / Deactivate")
        sel = st.selectbox("Select evaluator", list(ev_map.keys()), key="ev_active_sel")
        ev = ev_map[sel]
        c1, c2 = st.columns(2)
        if c1.button("Activate", disabled=ev.is_active, use_container_width=True):
            try:
                set_user_active(ev.id, True, user["id"])
                st.success("Evaluator activated.")
                st.rerun()
            except Exception as e:
                st.error(str(e))
        if c2.button("Deactivate", disabled=not ev.is_active, use_container_width=True):
            try:
                set_user_active(ev.id, False, user["id"])
                st.success("Evaluator deactivated.")
                st.rerun()
            except Exception as e:
                st.error(str(e))

with tab2:
    st.subheader("Add or Edit Evaluator")
    mode = st.radio("Mode", ["Add New Evaluator", "Edit Existing Evaluator"], horizontal=True)
    edit_ev = None
    if mode == "Edit Existing Evaluator":
        if not evaluators:
            st.info("No evaluators available to edit.")
        else:
            sel = st.selectbox("Evaluator to edit", list(ev_map.keys()), key="edit_ev_sel")
            edit_ev = ev_map[sel]
    with st.form("evaluator_form"):
        full_name = st.text_input("Full Name *", value=edit_ev.full_name if edit_ev else "")
        email = st.text_input("Email *", value=edit_ev.email if edit_ev else "")
        department = st.text_input("Department", value=(edit_ev.department or "") if edit_ev else "")
        designation = st.text_input("Designation", value=(edit_ev.designation or "") if edit_ev else "")
        password = st.text_input("Password *" if mode == "Add New Evaluator" else "New Password (leave blank to keep current)", type="password")
        is_active = st.checkbox("Active", value=edit_ev.is_active if edit_ev else True)
        submitted = st.form_submit_button("Save Evaluator", type="primary")
    if submitted:
        try:
            if mode == "Add New Evaluator":
                create_evaluator({"full_name": full_name, "email": email, "password": password, "department": department, "designation": designation}, user["id"])
                st.success("Evaluator account created.")
            else:
                if not edit_ev:
                    st.error("Select an evaluator to edit.")
                else:
                    data = {"full_name": full_name, "email": email, "department": department, "designation": designation, "role": "Evaluator", "is_active": is_active}
                    if password.strip():
                        data["password"] = password
                    update_user(edit_ev.id, data, user["id"])
                    st.success("Evaluator updated.")
            st.rerun()
        except Exception as e:
            st.error(str(e))

with tab3:
    st.subheader("Assignments Overview")
    st.caption("Evaluator assignments are managed from the Project Management page. This view summarizes current assignments.")
    with get_db() as db:
        assignments = db.execute(select(EvaluatorAssignment)).scalars().all()
    rows = []
    for p in projects:
        ev_names = [a.evaluator.full_name for a in p.assignments]
        rows.append({
            "Project": p.project_title,
            "Course": f"{p.course.course_code} - {p.course.course_name}" if p.course else "",
            "Group": p.group_number or "",
            "Assigned Evaluators": ", ".join(ev_names) if ev_names else "-",
            "Evaluator Count": len(ev_names),
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
