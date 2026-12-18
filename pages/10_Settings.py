import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import joinedload
from database import init_db, get_db, DATABASE_URL
from auth import require_role
from modules.ui import page_setup, top_header
from modules.nav import render_sidebar
from modules.audit_logger import log_action
from models import AuditLog
from config import BACKUP_DIR, DEFAULT_DB_PATH, APP_NAME, INSTITUTION_NAME

init_db()
page_setup("Settings & Audit Logs", icon="⚙️")
user = require_role("Administrator")


def _log_backup_download():
    with get_db() as db:
        log_action(
            db,
            user_id=user["id"],
            action="backup_download",
            entity_type="database",
            details="Administrator downloaded a database backup (contains password hashes)",
        )


render_sidebar()

top_header("Settings & Audit Logs", "Review system activity and manage database backups.")

tab1, tab2 = st.tabs(["Audit Logs", "Backup & System Info"])

with tab1:
    st.subheader("Audit Log")
    with get_db() as db:
        logs = db.execute(select(AuditLog).options(joinedload(AuditLog.user)).order_by(AuditLog.timestamp.desc()).limit(500)).unique().scalars().all()
    rows = []
    for l in logs:
        rows.append({
            "Timestamp (UTC)": l.timestamp.strftime("%Y-%m-%d %H:%M:%S") if l.timestamp else "",
            "User": l.user.full_name if l.user else "(system/unknown)",
            "Action": l.action,
            "Entity Type": l.entity_type or "",
            "Entity ID": l.entity_id if l.entity_id is not None else "",
            "Details": l.details or "",
        })
    df = pd.DataFrame(rows)
    if not df.empty:
        f1, f2 = st.columns(2)
        action_filter = f1.selectbox("Filter by action", ["All"] + sorted(df["Action"].dropna().unique().tolist()))
        user_filter = f2.selectbox("Filter by user", ["All"] + sorted(df["User"].dropna().unique().tolist()))
        view = df.copy()
        if action_filter != "All":
            view = view[view["Action"] == action_filter]
        if user_filter != "All":
            view = view[view["User"] == user_filter]
        st.dataframe(view, use_container_width=True, hide_index=True)
        st.caption(f"Showing {len(view)} of {len(df)} most recent log entries (max 500).")
    else:
        st.info("No audit log entries yet.")

with tab2:
    st.subheader("Database & Backup")
    import re
    is_sqlite = DATABASE_URL.startswith("sqlite")
    # Never display credentials or absolute server paths in the UI.
    masked_url = "SQLite (local file)" if is_sqlite else re.sub(
        r"(://)[^:/@]+:[^@]*@", r"\1****:****@", DATABASE_URL
    )
    st.write(f"**Database backend:** {'SQLite (file-based)' if is_sqlite else 'PostgreSQL (external, persistent)'}")
    st.write(f"**Connection:** `{masked_url}`")
    if is_sqlite:
        st.caption("Local database file and backup location are hidden for security.")
        st.warning(
            "SQLite stores all data in one local file. On Streamlit Community Cloud that file is "
            "**temporary** — data (including the admin account) is reset when the app sleeps, restarts, "
            "or redeploys. For live use, set `DATABASE_URL` to a persistent PostgreSQL database "
            "(see DEPLOYMENT.md)."
        )
    else:
        st.success("Using a persistent external database — data survives app restarts and redeploys.")

    if is_sqlite:
        if st.button("Create Backup Now", type="primary"):
            try:
                BACKUP_DIR.mkdir(parents=True, exist_ok=True)
                ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
                backup_path = BACKUP_DIR / f"evaluation_system_backup_{ts}.db"
                # Use sqlite online backup API for consistency
                src = sqlite3.connect(str(DEFAULT_DB_PATH))
                dst = sqlite3.connect(str(backup_path))
                with dst:
                    src.backup(dst)
                dst.close()
                src.close()
                with get_db() as db:
                    log_action(db, user_id=user["id"], action="database_backup", entity_type="database", entity_id=None,
                               details=f"Backup created: {backup_path.name}")
                st.success(f"Backup created: {backup_path.name}")
                st.caption("Backup files contain password hashes. Store them securely and delete old copies.")
                with open(backup_path, "rb") as f:
                    st.download_button(
                        "Download Backup File",
                        data=f.read(),
                        file_name=backup_path.name,
                        mime="application/octet-stream",
                        on_click=_log_backup_download,
                        use_container_width=True,
                    )
            except Exception as e:
                st.error(f"Backup failed: {e}")
    else:
        st.info("Automatic file backup is available for SQLite databases only. For external databases, use your database provider's backup tools.")

    st.markdown("### System Information")
    st.write(f"**Application:** {APP_NAME}")
    st.write(f"**Institution:** {INSTITUTION_NAME}")
    st.write("- Total marks per project: **35**")
    st.write("- Rating scale: Excellent 100%, Very Good 80%, Good 60%, Satisfactory 40%, Poor 20%, Not Demonstrated 0%")
    st.write("- Draft evaluations are editable; submitted evaluations are locked until reopened by an administrator.")

    # list backups
    if BACKUP_DIR.exists():
        backups = sorted(BACKUP_DIR.glob("*.db"), reverse=True)
        if backups:
            st.markdown("### Existing Backups")
            bdf = pd.DataFrame([{"File": b.name, "Size (KB)": round(b.stat().st_size/1024,2), "Modified": datetime.fromtimestamp(b.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")} for b in backups])
            st.dataframe(bdf, use_container_width=True, hide_index=True)
