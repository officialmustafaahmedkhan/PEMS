from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill("solid", fgColor="0F766E")
HEADER_FONT = Font(color="FFFFFF", bold=True)
TITLE_FONT = Font(size=14, bold=True, color="0B2545")
THIN = Side(style="thin")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

def _style_header_row(ws, row=1, max_col=None):
    max_col = max_col or ws.max_column
    for col in range(1, max_col + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER

def _autosize(ws):
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col[:200]:
            val = "" if cell.value is None else str(cell.value)
            max_len = max(max_len, len(val))
        ws.column_dimensions[col_letter].width = min(max(12, max_len + 2), 45)

def _write_table(ws, start_row, headers, rows):
    for i, h in enumerate(headers, start=1):
        ws.cell(row=start_row, column=i, value=h)
    _style_header_row(ws, start_row, len(headers))
    for r_idx, row in enumerate(rows, start=start_row + 1):
        for c_idx, val in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    _autosize(ws)
    return start_row + len(rows) + 2

def export_project_report_excel(report: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Project Report"
    ws["A1"] = report.get("institution_name", "Academic Institution")
    ws["A1"].font = TITLE_FONT
    ws["A2"] = "Individual Project Evaluation Report"
    ws["A2"].font = Font(size=12, bold=True)
    meta = [
        ("Course", f"{report.get('course_code','')} - {report.get('course_name','')}"),
        ("Semester / Year", f"{report.get('semester','')} / {report.get('academic_year','')}"),
        ("Project Title", report.get("project_title", "")),
        ("Group", report.get("group_number", "") or "-"),
        ("Students", ", ".join(report.get("students", [])) or "-"),
    ]
    row = 4
    for k, v in meta:
        ws.cell(row=row, column=1, value=k).font = Font(bold=True)
        ws.cell(row=row, column=2, value=v)
        row += 1
    row += 1
    for ev in report.get("evaluations", []):
        label = f"Evaluator: {ev.get('evaluator_name','')}"
        if ev.get("student_name"):
            label = f"Student: {ev.get('student_name')} | " + label
        ws.cell(row=row, column=1, value=label).font = Font(bold=True, color="0B2545")
        ws.cell(row=row, column=4, value=f"Status: {ev.get('status','')}")
        row += 1
        headers = ["Criterion", "Rating", "Awarded", "Maximum", "Comments"]
        rows = []
        for s in ev.get("scores", []):
            rows.append([s["criterion_name"], s["selected_rating"], s["awarded_points"], s["maximum_points"], s.get("comments") or ""])
        row = _write_table(ws, row, headers, rows)
        ws.cell(row=row-1, column=1, value="Total").font = Font(bold=True)
        ws.cell(row=row-1, column=3, value=ev.get("total_score"))
        ws.cell(row=row-1, column=4, value=ev.get("max_score", 35))
        row += 1
        ws.cell(row=row, column=1, value="Overall Comments").font = Font(bold=True)
        ws.cell(row=row, column=2, value=ev.get("overall_comments") or "")
        row += 1
        ws.cell(row=row, column=1, value="Strengths").font = Font(bold=True)
        ws.cell(row=row, column=2, value=ev.get("strengths") or "")
        row += 1
        ws.cell(row=row, column=1, value="Areas for Improvement").font = Font(bold=True)
        ws.cell(row=row, column=2, value=ev.get("areas_for_improvement") or "")
        row += 1
        ws.cell(row=row, column=1, value="Recommendations").font = Font(bold=True)
        ws.cell(row=row, column=2, value=ev.get("recommendations") or "")
        row += 2
    summary = report.get("consolidation", {})
    ws.cell(row=row, column=1, value="Consolidated Summary").font = Font(bold=True, size=12)
    row += 1
    for k, v in [
        ("Submitted Evaluations", summary.get("submitted_count", 0)),
        ("Average Score", summary.get("average")),
        ("Highest Score", summary.get("highest")),
        ("Lowest Score", summary.get("lowest")),
    ]:
        ws.cell(row=row, column=1, value=k).font = Font(bold=True)
        ws.cell(row=row, column=2, value=v if v is not None else "-")
        row += 1
    bio = BytesIO()
    wb.save(bio)
    return bio.getvalue()

def export_course_report_excel(report: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Course Report"
    ws["A1"] = report.get("institution_name", "Academic Institution")
    ws["A1"].font = TITLE_FONT
    ws["A2"] = "Course-wise Evaluation Report"
    ws["A2"].font = Font(size=12, bold=True)
    meta = [
        ("Course", f"{report.get('course_code','')} - {report.get('course_name','')}"),
        ("Semester / Year", f"{report.get('semester','')} / {report.get('academic_year','')}"),
        ("Department", report.get("department") or "-"),
        ("Total Projects", report.get("total_projects", 0)),
        ("Assigned Evaluations", report.get("assigned_evaluations", 0)),
        ("Completed Evaluations", report.get("completed_evaluations", 0)),
        ("Pending Evaluations", report.get("pending_evaluations", 0)),
    ]
    row = 4
    for k, v in meta:
        ws.cell(row=row, column=1, value=k).font = Font(bold=True)
        ws.cell(row=row, column=2, value=v)
        row += 1
    row += 1
    headers = ["Project Title", "Group", "Students", "Submitted Evals", "Pending Evals", "Average / 35", "Highest", "Lowest", "Percentage"]
    rows = []
    for p in report.get("projects", []):
        rows.append([p["project_title"], p.get("group_number") or "-", ", ".join(p.get("students", [])),
                     p.get("submitted_count", 0), p.get("pending_count", 0),
                     p.get("average"), p.get("highest"), p.get("lowest"), p.get("percentage")])
    _write_table(ws, row, headers, rows)
    bio = BytesIO()
    wb.save(bio)
    return bio.getvalue()

def export_evaluator_report_excel(report: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Evaluator Report"
    ws["A1"] = report.get("institution_name", "Academic Institution")
    ws["A1"].font = TITLE_FONT
    ws["A2"] = "Evaluator-wise Evaluation Report"
    ws["A2"].font = Font(size=12, bold=True)
    row = 4
    headers = ["Evaluator Name", "Email", "Department", "Assigned", "Completed", "Pending", "Completion %"]
    rows = []
    for e in report.get("evaluators", []):
        rows.append([e["full_name"], e["email"], e.get("department") or "-", e["assigned"], e["completed"], e["pending"], e["completion_pct"]])
    _write_table(ws, row, headers, rows)
    bio = BytesIO()
    wb.save(bio)
    return bio.getvalue()
