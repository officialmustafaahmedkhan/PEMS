from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, DateTime, Boolean, ForeignKey, Float, Text, UniqueConstraint, Index
)
from sqlalchemy.orm import relationship
from database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    full_name = Column(String(200), nullable=False)
    email = Column(String(200), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, index=True)  # Administrator / Evaluator
    department = Column(String(200), nullable=True)
    designation = Column(String(200), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    assignments = relationship("EvaluatorAssignment", back_populates="evaluator", cascade="all, delete-orphan")
    evaluations = relationship("Evaluation", back_populates="evaluator")
    audit_logs = relationship("AuditLog", back_populates="user")

class Course(Base):
    __tablename__ = "courses"
    id = Column(Integer, primary_key=True)
    course_code = Column(String(50), nullable=False)
    course_name = Column(String(200), nullable=False)
    semester = Column(String(50), nullable=False)
    academic_year = Column(String(50), nullable=False)
    department = Column(String(200), nullable=True)
    total_marks = Column(Integer, default=35, nullable=False)
    is_archived = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    projects = relationship("Project", back_populates="course")
    criteria = relationship("EvaluationCriterion", back_populates="course", cascade="all, delete-orphan", order_by="EvaluationCriterion.display_order")

    __table_args__ = (UniqueConstraint("course_code", "semester", "academic_year", name="uq_course_offering"),)

class Student(Base):
    __tablename__ = "students"
    id = Column(Integer, primary_key=True)
    registration_number = Column(String(100), nullable=False, unique=True, index=True)
    student_name = Column(String(200), nullable=False)
    email = Column(String(200), nullable=True)
    department = Column(String(200), nullable=True)

    project_links = relationship("ProjectStudent", back_populates="student", cascade="all, delete-orphan")

class Project(Base):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True)
    project_title = Column(String(300), nullable=False)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="RESTRICT"), nullable=False, index=True)
    group_number = Column(String(50), nullable=True)
    project_description = Column(Text, nullable=True)
    project_category = Column(String(120), nullable=True)
    submission_date = Column(DateTime, nullable=True)
    documentation_path = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    course = relationship("Course", back_populates="projects")
    student_links = relationship("ProjectStudent", back_populates="project", cascade="all, delete-orphan")
    assignments = relationship("EvaluatorAssignment", back_populates="project", cascade="all, delete-orphan")
    evaluations = relationship("Evaluation", back_populates="project", cascade="all, delete-orphan")

class ProjectStudent(Base):
    __tablename__ = "project_students"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="RESTRICT"), nullable=False, index=True)

    project = relationship("Project", back_populates="student_links")
    student = relationship("Student", back_populates="project_links")

    __table_args__ = (UniqueConstraint("project_id", "student_id", name="uq_project_student"),)

class EvaluatorAssignment(Base):
    __tablename__ = "evaluator_assignments"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    evaluator_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    weight = Column(Float, default=1.0, nullable=False)
    assigned_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    project = relationship("Project", back_populates="assignments")
    evaluator = relationship("User", back_populates="assignments")

    __table_args__ = (UniqueConstraint("project_id", "evaluator_id", name="uq_project_evaluator"),)

class EvaluationCriterion(Base):
    __tablename__ = "evaluation_criteria"
    id = Column(Integer, primary_key=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    criterion_name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    maximum_points = Column(Float, nullable=False)
    display_order = Column(Integer, default=0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    course = relationship("Course", back_populates="criteria")
    scores = relationship("EvaluationScore", back_populates="criterion")

class Evaluation(Base):
    __tablename__ = "evaluations"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    evaluator_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=True, index=True)
    total_score = Column(Float, default=0.0, nullable=False)
    overall_comments = Column(Text, nullable=True)
    strengths = Column(Text, nullable=True)
    areas_for_improvement = Column(Text, nullable=True)
    recommendations = Column(Text, nullable=True)
    status = Column(String(20), default="Draft", nullable=False)  # Draft / Submitted
    submitted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    project = relationship("Project", back_populates="evaluations")
    evaluator = relationship("User", back_populates="evaluations")
    student = relationship("Student")
    scores = relationship("EvaluationScore", back_populates="evaluation", cascade="all, delete-orphan")

    __table_args__ = (UniqueConstraint("project_id", "evaluator_id", "student_id", name="uq_project_evaluator_student_eval"),)

class EvaluationScore(Base):
    __tablename__ = "evaluation_scores"
    id = Column(Integer, primary_key=True)
    evaluation_id = Column(Integer, ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False, index=True)
    criterion_id = Column(Integer, ForeignKey("evaluation_criteria.id", ondelete="RESTRICT"), nullable=False, index=True)
    criterion_name_snapshot = Column(String(200), nullable=False)
    selected_rating = Column(String(50), nullable=False)
    rating_percentage = Column(Float, nullable=False)
    maximum_points = Column(Float, nullable=False)
    awarded_points = Column(Float, nullable=False)
    comments = Column(Text, nullable=True)

    evaluation = relationship("Evaluation", back_populates="scores")
    criterion = relationship("EvaluationCriterion", back_populates="scores")

    __table_args__ = (UniqueConstraint("evaluation_id", "criterion_id", name="uq_eval_criterion"),)

class LoginAttempt(Base):
    """DB-backed failed-login counter used for temporary account lockout."""
    __tablename__ = "login_attempts"
    id = Column(Integer, primary_key=True)
    email = Column(String(200), nullable=False, unique=True, index=True)
    failed_count = Column(Integer, default=0, nullable=False)
    first_failed_at = Column(DateTime, nullable=True)
    last_failed_at = Column(DateTime, nullable=True)
    locked_until = Column(DateTime, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(100), nullable=False)
    entity_type = Column(String(100), nullable=True)
    entity_id = Column(Integer, nullable=True)
    details = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    user = relationship("User", back_populates="audit_logs")

Index("ix_eval_project_status", Evaluation.project_id, Evaluation.status)
