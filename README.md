# Academic Project Evaluation Management System (PEMS)

A complete, database-driven academic project evaluation system built with **Python + Streamlit + SQLite/SQLAlchemy**.

## Features
- Role-based access (Administrator / Evaluator)
- Course, student, project, and evaluator management
- 35-point rating-based evaluation rubric (configurable per course)
- Automatic score calculation (no manual override)
- Draft save + final submission locking
- Multiple evaluators per project with consolidated averages
- Admin dashboard with Plotly analytics
- PDF and Excel report exports
- SQLite persistence with backup utility
- Audit logging

## Tech Stack
- Python 3.11+
- Streamlit
- SQLite (default) via SQLAlchemy
- Pandas, Plotly, ReportLab, OpenPyXL, bcrypt

## Project Structure
`
project_evaluation_system/
  app.py
  config.py
  database.py
  models.py
  auth.py
  requirements.txt
  README.md
  pages/
    1_Admin_Dashboard.py
    2_Course_Management.py
    3_Student_Management.py
    4_Project_Management.py
    5_Evaluator_Management.py
    6_Evaluator_Portal.py
    7_Evaluation_Results.py
    8_Reports.py
    9_User_Management.py
    10_Settings.py
  modules/
    scoring_engine.py
    evaluation_service.py
    course_service.py
    project_service.py
    student_service.py
    evaluator_service.py
    report_generator.py
    excel_export.py
    pdf_export.py
    audit_logger.py
    ui.py
    nav.py
  database/
    evaluation_system.db        (created automatically)
    uploads/                    (uploaded project documents)
    backup/                     (database backups)
  assets/
    styles.css
  .streamlit/
    config.toml
`

## 1. Prerequisites
- Python 3.11 or newer (3.11+ recommended)
- pip

Check versions:
`ash
python --version
pip --version
`

## 2. Create and Activate a Virtual Environment
From the project folder:

### Windows (PowerShell)
`powershell
cd D:\project_evaluation_system
python -m venv .venv
.\.venv\Scripts\Activate.ps1
`

### Windows (CMD)
`cmd
cd D:\project_evaluation_system
python -m venv .venv
.venv\Scripts\activate.bat
`

### macOS/Linux
`ash
cd project_evaluation_system
python3 -m venv .venv
source .venv/bin/activate
`

## 3. Install Dependencies
`ash
pip install -r requirements.txt
`

## 4. Database Initialization
No manual migration step is required for first run.
- The SQLite database is created automatically on first launch at database/evaluation_system.db.
- Tables are created automatically by SQLAlchemy (init_db()).

Optional: set a custom database URL (must be a SQLAlchemy URL):
`powershell
 = "sqlite:///D:/project_evaluation_system/database/evaluation_system.db"
`

For Streamlit secrets (.streamlit/secrets.toml):
`	oml
DATABASE_URL = "sqlite:///D:/project_evaluation_system/database/evaluation_system.db"
INSTITUTION_NAME = "Your Institution Name"
`

## 5. Run the Application
`ash
streamlit run app.py
`

The app opens in your browser (usually http://localhost:8501).

## 6. First-Time Administrator Setup
On the first run (when no administrator exists), the login page shows a **First-Time Administrator Setup** form.
- Enter the administrator name, email, and password (min 8 characters).
- After creation, sign in with those credentials.

No default admin password is hardcoded.

## 7. Typical Admin Workflow
1. **Login** as Administrator.
2. **Courses**: add a course (code, name, semester, year, department). A default 35-point rubric is created automatically.
3. **Rubric**: adjust criteria if needed (total must equal exactly 35). Rubrics are locked once submitted evaluations exist for that course.
4. **Students**: add students manually or import from Excel.
5. **Evaluators**: create evaluator accounts (email + password).
6. **Projects**: create projects, assign students/groups, upload documentation, assign evaluators.
7. **Evaluation Results**: monitor submitted scores and consolidated averages; reopen submissions if needed.
8. **Reports**: download PDF/Excel project, course, and evaluator reports.

## 8. Evaluator Workflow
1. Login with evaluator credentials.
2. Open **My Evaluations**.
3. Select an assigned project.
4. Rate each criterion (Excellent/Very Good/Good/Satisfactory/Poor/Not Demonstrated).
5. Review auto-calculated points and total (/35).
6. **Save as Draft** or **Submit Final Evaluation** (submission locks the evaluation).

## 9. Scoring Model (35 Points)
Default rubric:
- Problem Identification & Understanding (5)
- Innovation & Creativity (5)
- Technical Implementation (10)
- Functionality & Demonstration (5)
- Methodology & Approach (4)
- Presentation & Communication (3)
- Documentation & Q&A (3)

Rating percentages:
- Excellent = 100%
- Very Good = 80%
- Good = 60%
- Satisfactory = 40%
- Poor = 20%
- Not Demonstrated = 0%

Formula: Awarded Points = Maximum Criterion Points × Rating Percentage / 100

## 10. Database Backup & Recovery
### Backup (from app)
- Login as Administrator → **Settings / Audit** → **Create Backup Now**.
- Backups are saved to database/backup/ and can be downloaded.

### Manual backup
Copy database/evaluation_system.db to a safe location while the app is stopped.

### Recovery
1. Stop the app.
2. Replace database/evaluation_system.db with the backup copy.
3. Start the app again.

## 11. Deployment Notes
The app runs on Streamlit-compatible hosting.

### Live deployment (important)
**Streamlit Community Cloud does not keep local files across sleeps, restarts, or redeploys.**
A local SQLite file is recreated empty, so the admin account and all data disappear.

For live use, set `DATABASE_URL` to a persistent PostgreSQL database (Neon, Supabase, etc.).
The app automatically switches from SQLite to PostgreSQL when this variable is set, and creates
its tables on first launch.

See **[DEPLOYMENT.md](DEPLOYMENT.md)** for the full step-by-step guide (free PostgreSQL setup,
Streamlit secrets, private-repo access, and the live checklist).

### Run locally
`ash
streamlit run app.py
`

## 12. Security Notes
- Passwords are hashed with bcrypt.
- Role-based access is enforced on each page.
- Evaluators can only access their assigned projects.
- Evaluation scores are calculated server-side.
- Audit logs record key actions, including failed logins and backup downloads.
- Failed logins are throttled (5 attempts -> 5-minute lockout) and recorded in the database.
- Uploaded documents are content-checked and stored under randomized keys; server paths are not exposed.
- Configure secrets via environment variables or .streamlit/secrets.toml (do not commit secrets).
- See **[SECURITY.md](SECURITY.md)** for the deployment hardening checklist and known limits.
