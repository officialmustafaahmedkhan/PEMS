import streamlit as st
from pathlib import Path

def inject_css():
    css_path = Path(__file__).resolve().parent.parent / "assets" / "styles.css"
    css = ""
    if css_path.exists():
        css = css_path.read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)

def page_setup(title: str, icon: str = "🎓", layout: str = "wide"):
    st.set_page_config(page_title=title, page_icon=icon, layout=layout)
    inject_css()

def top_header(title: str, subtitle: str = None):
    st.markdown(f"<div class='app-title'>{title}</div>", unsafe_allow_html=True)
    if subtitle:
        st.markdown(f"<div class='app-subtitle'>{subtitle}</div>", unsafe_allow_html=True)

def status_badge(status: str) -> str:
    s = (status or "").lower()
    if s in ("submitted", "completed", "active"):
        cls = "badge badge-green"
    elif s in ("draft", "pending"):
        cls = "badge badge-amber"
    elif s in ("inactive", "locked"):
        cls = "badge badge-red"
    else:
        cls = "badge badge-blue"
    return f"<span class='{cls}'>{status}</span>"

def kpi_card(label: str, value, tone: str = "teal"):
    st.markdown(
        f"""
        <div class='kpi-card kpi-{tone}'>
          <div class='kpi-label'>{label}</div>
          <div class='kpi-value'>{value}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

def sidebar_user_card():
    user = st.session_state.get("auth_user")
    if not user:
        return
    st.sidebar.markdown(
        f"""
        <div class='sidebar-user'>
          <div class='sidebar-user-name'>{user.get('full_name','')}</div>
          <div class='sidebar-user-role'>{user.get('role','')}</div>
          <div class='sidebar-user-email'>{user.get('email','')}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

def confirm_action(label: str, key: str) -> bool:
    return st.session_state.get(key, False)
