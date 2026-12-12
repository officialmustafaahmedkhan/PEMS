import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
from database import init_db
from auth import require_role
from modules.ui import page_setup, top_header
from modules.nav import render_sidebar
from modules.project_service import list_projects
from modules.course_service import list_courses
from modules.report_generator import get_project_report, get_course_report, get_evaluator_report
from modules.excel_export import export_project_report_excel, export_course_report_excel, export_evaluator_report_excel
from modules.pdf_export import export_project_report_pdf, export_course_report_pdf, export_evaluator_report_pdf

init_db()
page_setup("Reports", icon="📄")
user = require_role("Administrator")
render_sidebar()

top_header("Reports & Exports", "Generate professional PDF and Excel reports for projects, courses, and evaluators.")

projects = list_projects()
courses = list_courses(include_archived=True)
consolidation_method = st.selectbox("Consolidation Method", ["Simple Average", "Weighted Average"], index=0)

tab1, tab2, tab3 = st.tabs(["Individual Project Report", "Course-wise Report", "Evaluator-wise Report"])

with tab1:
    st.subheader("Individual Project Report")
    if not projects:
        st.info("No projects available.")
    else:
        proj_map = {f"#{p.id} - {p.project_title} ({p.course.course_code if p.course else ''})": p.id for p in projects}
        sel = st.selectbox("Select project", list(proj_map.keys()))
        if st.button("Generate Project Report", type="primary"):
            try:
                report = get_project_report(proj_map[sel], method=consolidation_method)
                st.session_state["project_report"] = report
                st.success("Report generated.")
            except Exception as e:
                st.error(str(e))
        report = st.session_state.get("project_report")
        if report:
            st.markdown(f"**Project:** {report['project_title']}")
            st.markdown(f"**Course:** {report['course_code']} - {report['course_name']} ({report['semester']} {report['academic_year']})")
            st.markdown(f"**Students:** {', '.join(report['students']) or '-'}")
            cons = report.get("consolidation", {})
            st.markdown(f"**Consolidated:** Submitted={cons.get('submitted_count',0)}, Average={cons.get('average')}, Highest={cons.get('highest')}, Lowest={cons.get('lowest')}")
            for ev in report.get("evaluations", []):
                with st.expander(f"{ev['evaluator_name']} - {ev['status']} - {float(ev['total_score']):.2f}/35"):
                    st.table([{"Criterion": s["criterion_name"], "Rating": s["selected_rating"], "Awarded": s["awarded_points"], "Max": s["maximum_points"], "Comments": s.get("comments") or ""} for s in ev.get("scores", [])])
                    st.write(f"**Overall Comments:** {ev.get('overall_comments') or '-'}")
                    st.write(f"**Strengths:** {ev.get('strengths') or '-'}")
                    st.write(f"**Areas for Improvement:** {ev.get('areas_for_improvement') or '-'}")
                    st.write(f"**Recommendations:** {ev.get('recommendations') or '-'}")
            col1, col2 = st.columns(2)
            col1.download_button("Download PDF", data=export_project_report_pdf(report), file_name=f"project_report_{report['project_id']}.pdf", mime="application/pdf")
            col2.download_button("Download Excel", data=export_project_report_excel(report), file_name=f"project_report_{report['project_id']}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

with tab2:
    st.subheader("Course-wise Report")
    if not courses:
        st.info("No courses available.")
    else:
        course_map = {f"{c.course_code} - {c.course_name} ({c.semester} {c.academic_year})": c.id for c in courses}
        sel = st.selectbox("Select course", list(course_map.keys()))
        if st.button("Generate Course Report", type="primary"):
            try:
                report = get_course_report(course_map[sel], method=consolidation_method)
                st.session_state["course_report"] = report
                st.success("Report generated.")
            except Exception as e:
                st.error(str(e))
        report = st.session_state.get("course_report")
        if report:
            st.markdown(f"**Course:** {report['course_code']} - {report['course_name']} ({report['semester']} {report['academic_year']})")
            st.markdown(f"**Projects:** {report['total_projects']} | **Assigned:** {report['assigned_evaluations']} | **Completed:** {report['completed_evaluations']} | **Pending:** {report['pending_evaluations']}")
            st.dataframe(report["projects"], use_container_width=True)
            col1, col2 = st.columns(2)
            col1.download_button("Download PDF", data=export_course_report_pdf(report), file_name=f"course_report_{report['course_id']}.pdf", mime="application/pdf")
            col2.download_button("Download Excel", data=export_course_report_excel(report), file_name=f"course_report_{report['course_id']}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

with tab3:
    st.subheader("Evaluator-wise Report")
    if st.button("Generate Evaluator Report", type="primary"):
        try:
            report = get_evaluator_report()
            st.session_state["evaluator_report"] = report
            st.success("Report generated.")
        except Exception as e:
            st.error(str(e))
    report = st.session_state.get("evaluator_report")
    if report:
        st.dataframe(report["evaluators"], use_container_width=True)
        col1, col2 = st.columns(2)
        col1.download_button("Download PDF", data=export_evaluator_report_pdf(report), file_name="evaluator_report.pdf", mime="application/pdf")
        col2.download_button("Download Excel", data=export_evaluator_report_excel(report), file_name="evaluator_report.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
