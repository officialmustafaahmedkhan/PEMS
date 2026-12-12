import streamlit as st
from auth import get_current_user, logout_user
from modules.ui import sidebar_user_card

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
            if st.button("Logout", use_container_width=True, key="logout_btn"):
                logout_user()
                st.rerun()
        else:
            st.info("Sign in to access the system.")
