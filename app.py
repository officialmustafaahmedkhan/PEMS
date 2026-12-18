import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import streamlit as st
from database import init_db
from auth import authenticate, login_user, logout_user, get_current_user, has_any_admin, create_initial_admin
from modules.ui import page_setup, top_header, sidebar_user_card

# Initialize database
init_db()

page_setup("PEMS - Login", icon="🎓")

def render_sidebar():
    user = get_current_user()
    with st.sidebar:
        st.markdown("## PEMS")
        st.caption("Academic Project Evaluation Management System")
        if user:
            sidebar_user_card()
            if user["role"] == "Administrator":
                st.page_link("app.py", label="Home", icon="🏠")
                st.page_link("pages/1_Admin_Dashboard.py", label="Dashboard", icon="📊")
                st.page_link("pages/2_Course_Management.py", label="Courses", icon="📚")
                st.page_link("pages/3_Student_Management.py", label="Students", icon="🧑‍🎓")
                st.page_link("pages/4_Project_Management.py", label="Projects", icon="📁")
                st.page_link("pages/5_Evaluator_Management.py", label="Evaluators", icon="👩‍🏫")
                st.page_link("pages/7_Evaluation_Results.py", label="Evaluation Results", icon="📝")
                st.page_link("pages/8_Reports.py", label="Reports", icon="📄")
                st.page_link("pages/9_User_Management.py", label="User Management", icon="👤")
                st.page_link("pages/10_Settings.py", label="Settings / Audit", icon="⚙️")
            else:
                st.page_link("app.py", label="Home", icon="🏠")
                st.page_link("pages/6_Evaluator_Portal.py", label="My Evaluations", icon="📝")
            st.divider()
            if st.button("Logout", use_container_width=True):
                logout_user()
                st.rerun()
        else:
            st.info("Sign in to access the system.")

render_sidebar()

user = get_current_user()
if user:
    top_header("Academic Project Evaluation Management System", "Secure project evaluation workflow for academic institutions.")
    st.success(f"Welcome, {user['full_name']} ({user['role']}).")
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### Quick Start")
        if user["role"] == "Administrator":
            st.write("- Use **Dashboard** to monitor evaluation progress.")
            st.write("- Manage **Courses, Students, Projects, and Evaluators** from the sidebar.")
            st.write("- Configure the 35-point rubric per course and assign evaluators to projects.")
            st.write("- View consolidated results and export PDF/Excel reports.")
            if st.button("Go to Admin Dashboard", type="primary"):
                st.switch_page("pages/1_Admin_Dashboard.py")
        else:
            st.write("- Open **My Evaluations** to see projects assigned to you.")
            st.write("- Rate each criterion, review the auto-calculated score, and save drafts or submit.")
            st.write("- Submitted evaluations are locked; contact the administrator if a reopening is needed.")
            if st.button("Go to My Evaluations", type="primary"):
                st.switch_page("pages/6_Evaluator_Portal.py")
    with col2:
        st.markdown("### System Notes")
        st.write("- Evaluation total: **35 points**")
        st.write("- Ratings: Excellent (100%), Very Good (80%), Good (60%), Satisfactory (40%), Poor (20%), Not Demonstrated (0%)")
        st.write("- All records are stored in the configured database.")
        st.write("- Draft and submitted evaluation states are tracked separately.")
    st.stop()

# Not logged in
top_header("Academic Project Evaluation Management System", "Sign in to manage or complete project evaluations.")

if not has_any_admin():
    st.warning("No administrator account exists. Create the first administrator account to initialize the system.")
    with st.form("initial_admin_setup"):
        st.subheader("First-Time Administrator Setup")
        full_name = st.text_input("Full Name *")
        email = st.text_input("Email *")
        department = st.text_input("Department")
        designation = st.text_input("Designation")
        password = st.text_input("Password *", type="password", help="Minimum 8 characters. Avoid common passwords.")
        confirm = st.text_input("Confirm Password *", type="password")
        submitted = st.form_submit_button("Create Administrator Account", type="primary")
    if submitted:
        if password != confirm:
            st.error("Passwords do not match.")
        else:
            try:
                create_initial_admin(full_name, email, password, department, designation)
                st.success("Administrator account created. Please log in.")
                st.rerun()
            except Exception as e:
                st.error(str(e))
    st.stop()

with st.form("login_form"):
    st.subheader("Login")
    email = st.text_input("Email")
    password = st.text_input("Password", type="password")
    submitted = st.form_submit_button("Sign In", type="primary")

if submitted:
    user_data, err = authenticate(email, password)
    if err:
        st.error(err)
    else:
        login_user(user_data)
        st.rerun()

st.caption("Use your assigned administrator or evaluator credentials. Contact the administrator for account access.")
