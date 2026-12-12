import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
from database import init_db
from auth import require_role, hash_password
from modules.ui import page_setup, top_header
from modules.nav import render_sidebar
from modules.evaluator_service import list_all_users, update_user, set_user_active
from modules.audit_logger import log_action
from database import get_db
from models import User
from sqlalchemy import select, func

init_db()
page_setup("User Management", icon="👤")
user = require_role("Administrator")
render_sidebar()

top_header("User Management", "Manage administrator and evaluator accounts.")

users = list_all_users()
user_map = {f"{u.full_name} ({u.email}) [{u.role}]": u for u in users}

tab1, tab2 = st.tabs(["Users", "Add / Edit User"])

with tab1:
    rows = [{
        "ID": u.id,
        "Name": u.full_name,
        "Email": u.email,
        "Role": u.role,
        "Department": u.department or "",
        "Designation": u.designation or "",
        "Active": "Yes" if u.is_active else "No",
        "Created": u.created_at.strftime("%Y-%m-%d") if u.created_at else "",
    } for u in users]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.markdown("#### Activate / Deactivate")
    sel = st.selectbox("Select user", list(user_map.keys()))
    target = user_map[sel]
    c1, c2 = st.columns(2)
    if c1.button("Activate", disabled=target.is_active, use_container_width=True):
        try:
            set_user_active(target.id, True, user["id"])
            st.success("User activated.")
            st.rerun()
        except Exception as e:
            st.error(str(e))
    if c2.button("Deactivate", disabled=not target.is_active, use_container_width=True):
        try:
            set_user_active(target.id, False, user["id"])
            st.success("User deactivated.")
            st.rerun()
        except Exception as e:
            st.error(str(e))

with tab2:
    mode = st.radio("Mode", ["Add New User", "Edit Existing User"], horizontal=True)
    edit_u = None
    if mode == "Edit Existing User":
        sel = st.selectbox("User to edit", list(user_map.keys()), key="edit_user_sel")
        edit_u = user_map[sel]
    with st.form("user_form"):
        full_name = st.text_input("Full Name *", value=edit_u.full_name if edit_u else "")
        email = st.text_input("Email *", value=edit_u.email if edit_u else "")
        role = st.selectbox("Role *", ["Administrator", "Evaluator"], index=0 if (edit_u and edit_u.role == "Administrator") else 1)
        department = st.text_input("Department", value=(edit_u.department or "") if edit_u else "")
        designation = st.text_input("Designation", value=(edit_u.designation or "") if edit_u else "")
        password = st.text_input("Password *" if mode == "Add New User" else "New Password (leave blank to keep current)", type="password")
        is_active = st.checkbox("Active", value=edit_u.is_active if edit_u else True)
        submitted = st.form_submit_button("Save User", type="primary")
    if submitted:
        try:
            if mode == "Add New User":
                if not password or len(password) < 8:
                    st.error("Password must be at least 8 characters.")
                else:
                    with get_db() as db:
                        em = email.strip().lower()
                        exists = db.execute(select(User).where(func.lower(User.email) == em)).scalar_one_or_none()
                        if exists:
                            raise ValueError("A user with this email already exists.")
                        if role not in ("Administrator", "Evaluator"):
                            raise ValueError("Invalid role.")
                        new_user = User(full_name=full_name.strip(), email=em, password_hash=hash_password(password),
                                        role=role, department=department.strip() or None, designation=designation.strip() or None,
                                        is_active=is_active)
                        db.add(new_user)
                        db.flush()
                        log_action(db, user_id=user["id"], action="create_user", entity_type="user", entity_id=new_user.id,
                                   details=f"Created user {em} role={role}")
                    st.success("User created.")
                    st.rerun()
            else:
                data = {"full_name": full_name, "email": email, "role": role, "department": department, "designation": designation, "is_active": is_active}
                if password.strip():
                    data["password"] = password
                update_user(edit_u.id, data, user["id"])
                st.success("User updated.")
                st.rerun()
        except Exception as e:
            st.error(str(e))
