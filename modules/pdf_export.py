from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether, ListFlowable, ListItem
from reportlab.lib.enums import TA_CENTER
import os

def _styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], fontSize=16, leading=20, alignment=TA_CENTER, spaceAfter=12, textColor=colors.HexColor("#0B2545")))
    styles.add(ParagraphStyle(name="SubTitle", parent=styles["Normal"], fontSize=11, leading=14, alignment=TA_CENTER, spaceAfter=12, textColor=colors.HexColor("#334155")))
    styles.add(ParagraphStyle(name="Section", parent=styles["Normal"], fontSize=11, leading=14, spaceBefore=6, spaceAfter=6, textColor=colors.HexColor("#0F766E"), fontName="Helvetica-Bold"))
    styles.add(ParagraphStyle(name="Small", parent=styles["Normal"], fontSize=9, leading=11))
    styles.add(ParagraphStyle(name="Cell", parent=styles["Normal"], fontSize=8.5, leading=10))
    styles.add(ParagraphStyle(name="CellHdr", parent=styles["Normal"], fontSize=8.5, leading=10, textColor=colors.white, fontName="Helvetica-Bold"))
    return styles

def _tbl(data, col_widths=None, header=True):
    styles = _styles()
    # wrap cell contents
    wrapped = []
    for i, row in enumerate(data):
        wrow = []
        for cell in row:
            if isinstance(cell, Paragraph):
                wrow.append(cell)
            else:
                txt = "" if cell is None else str(cell)
                style = styles["CellHdr"] if header and i == 0 else styles["Cell"]
                wrow.append(Paragraph(txt.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), style))
        wrapped.append(wrow)
    t = Table(wrapped, colWidths=col_widths, repeatRows=1 if header else 0)
    style = TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#0F766E")) if header else ("BACKGROUND", (0,0), (-1,0), colors.white),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTSIZE", (0,0), (-1,-1), 8.5),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("PADDING", (0,0), (-1,-1), 4),
    ])
    t.setStyle(style)
    return t

def _meta_table(meta_items):
    data = [[Paragraph(f"<b>{k}</b>", _styles()["Small"]), Paragraph(str(v), _styles()["Small"])] for k, v in meta_items]
    t = Table(data, colWidths=[1.8*inch, 5.2*inch])
    t.setStyle(TableStyle([
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("FONTSIZE", (0,0), (-1,-1), 9),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4),
    ]))
    return t

def export_project_report_pdf(report: dict) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=0.5*inch, rightMargin=0.5*inch, topMargin=0.5*inch, bottomMargin=0.5*inch)
    styles = _styles()
    story = []
    # logo
    logo_path = report.get("logo_path")
    if logo_path and os.path.exists(logo_path):
        try:
            from reportlab.platypus import Image
            story.append(Image(logo_path, width=0.8*inch, height=0.8*inch))
            story.append(Spacer(1, 0.05*inch))
        except Exception:
            pass
    story.append(Paragraph(report.get("institution_name", "Academic Institution"), styles["ReportTitle"]))
    story.append(Paragraph("Individual Project Evaluation Report", styles["SubTitle"]))
    story.append(_meta_table([
        ("Course", f"{report.get('course_code','')} - {report.get('course_name','')}"),
        ("Semester / Year", f"{report.get('semester','')} / {report.get('academic_year','')}"),
        ("Project Title", report.get("project_title", "")),
        ("Group", report.get("group_number", "") or "-"),
        ("Students", ", ".join(report.get("students", [])) or "-"),
    ]))
    story.append(Spacer(1, 0.15*inch))

    for ev in report.get("evaluations", []):
        who = ev.get('evaluator_name','')
        student = ev.get('student_name')
        label = f"Student: {student} | Evaluator: {who} ({ev.get('status','')})" if student else f"Evaluator: {who} ({ev.get('status','')})"
        story.append(Paragraph(label, styles["Section"]))
        data = [["Criterion", "Rating", "Awarded", "Max", "Comments"]]
        for s in ev.get("scores", []):
            data.append([s["criterion_name"], s["selected_rating"], f"{s['awarded_points']:.2f}", f"{s['maximum_points']:.2f}", s.get("comments") or ""])
        data.append(["TOTAL", "", f"{float(ev.get('total_score',0)):.2f}", f"{float(ev.get('max_score',35)):.2f}", ""])
        story.append(_tbl(data, col_widths=[1.8*inch, 0.9*inch, 0.6*inch, 0.5*inch, 3.2*inch]))
        story.append(Spacer(1, 0.05*inch))
        for label, key in [("Overall Comments", "overall_comments"), ("Strengths", "strengths"), ("Areas for Improvement", "areas_for_improvement"), ("Recommendations", "recommendations")]:
            val = ev.get(key) or "-"
            story.append(Paragraph(f"<b>{label}:</b> {str(val).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')}", styles["Small"]))
        story.append(Spacer(1, 0.1*inch))

    summary = report.get("consolidation", {})
    story.append(Paragraph("Consolidated Summary", styles["Section"]))
    summary_rows = [
        ["Submitted Evaluations", str(summary.get("submitted_count", 0))],
        ["Average Score", f"{summary.get('average'):.2f} / 35" if summary.get("average") is not None else "-"],
        ["Highest Score", f"{summary.get('highest'):.2f} / 35" if summary.get("highest") is not None else "-"],
        ["Lowest Score", f"{summary.get('lowest'):.2f} / 35" if summary.get("lowest") is not None else "-"],
        ["Percentage", f"{(summary.get('average')/35*100):.2f}%" if summary.get("average") is not None else "-"],
    ]
    story.append(_tbl([["Metric", "Value"]] + summary_rows, col_widths=[3.0*inch, 4.0*inch]))
    doc.build(story)
    return buf.getvalue()

def export_course_report_pdf(report: dict) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=0.4*inch, rightMargin=0.4*inch, topMargin=0.5*inch, bottomMargin=0.5*inch)
    styles = _styles()
    story = []
    story.append(Paragraph(report.get("institution_name", "Academic Institution"), styles["ReportTitle"]))
    story.append(Paragraph("Course-wise Evaluation Report", styles["SubTitle"]))
    story.append(_meta_table([
        ("Course", f"{report.get('course_code','')} - {report.get('course_name','')}"),
        ("Semester / Year", f"{report.get('semester','')} / {report.get('academic_year','')}"),
        ("Department", report.get("department") or "-"),
        ("Total Projects", str(report.get("total_projects", 0))),
        ("Assigned Evaluations", str(report.get("assigned_evaluations", 0))),
        ("Completed / Pending", f"{report.get('completed_evaluations', 0)} / {report.get('pending_evaluations', 0)}"),
    ]))
    story.append(Spacer(1, 0.15*inch))
    data = [["Project", "Group", "Submitted", "Pending", "Average", "Highest", "Lowest", "%"]]
    for p in report.get("projects", []):
        avg = f"{p['average']:.2f}" if p.get('average') is not None else "-"
        hi = f"{p['highest']:.2f}" if p.get('highest') is not None else "-"
        lo = f"{p['lowest']:.2f}" if p.get('lowest') is not None else "-"
        pct = f"{p['percentage']:.2f}%" if p.get('percentage') is not None else "-"
        data.append([p["project_title"], p.get("group_number") or "-", str(p.get("submitted_count",0)), str(p.get("pending_count",0)), avg, hi, lo, pct])
    story.append(_tbl(data, col_widths=[2.2*inch, 0.6*inch, 0.7*inch, 0.6*inch, 0.7*inch, 0.7*inch, 0.7*inch, 0.6*inch]))
    doc.build(story)
    return buf.getvalue()

def export_evaluator_report_pdf(report: dict) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=0.5*inch, rightMargin=0.5*inch, topMargin=0.5*inch, bottomMargin=0.5*inch)
    styles = _styles()
    story = []
    story.append(Paragraph(report.get("institution_name", "Academic Institution"), styles["ReportTitle"]))
    story.append(Paragraph("Evaluator-wise Evaluation Report", styles["SubTitle"]))
    story.append(Spacer(1, 0.1*inch))
    data = [["Evaluator", "Email", "Department", "Assigned", "Completed", "Pending", "Completion %"]]
    for e in report.get("evaluators", []):
        data.append([e["full_name"], e["email"], e.get("department") or "-", str(e["assigned"]), str(e["completed"]), str(e["pending"]), f"{e['completion_pct']:.2f}%"])
    story.append(_tbl(data, col_widths=[1.4*inch, 1.8*inch, 1.1*inch, 0.7*inch, 0.8*inch, 0.7*inch, 0.9*inch]))
    doc.build(story)
    return buf.getvalue()
