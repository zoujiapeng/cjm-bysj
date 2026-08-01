from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class User(TimestampMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(80), nullable=False)
    role = db.Column(db.String(24), nullable=False, index=True)  # student/counselor/psychologist/admin
    phone = db.Column(db.String(32))
    email = db.Column(db.String(120))
    active = db.Column(db.Boolean, default=True, nullable=False)
    must_change_password = db.Column(db.Boolean, default=True, nullable=False)
    last_login_at = db.Column(db.DateTime(timezone=True))

    student_profile = db.relationship(
        "Student",
        foreign_keys="Student.user_id",
        back_populates="user",
        uselist=False,
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class Student(TimestampMixin, db.Model):
    __tablename__ = "students"

    id = db.Column(db.Integer, primary_key=True)
    student_no = db.Column(db.String(32), unique=True, nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False, index=True)
    gender = db.Column(db.String(16))
    department = db.Column(db.String(100), nullable=False, index=True)
    major = db.Column(db.String(100))
    grade = db.Column(db.String(20), index=True)
    class_name = db.Column(db.String(80), index=True)
    phone = db.Column(db.String(32))
    email = db.Column(db.String(120))
    emergency_contact = db.Column(db.String(80))
    emergency_phone = db.Column(db.String(32))
    status = db.Column(db.String(20), default="active", nullable=False)
    risk_level = db.Column(db.String(20), default="low", nullable=False, index=True)
    risk_score = db.Column(db.Integer, default=0, nullable=False)
    last_assessed_at = db.Column(db.DateTime(timezone=True))

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True)
    counselor_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)

    user = db.relationship("User", foreign_keys=[user_id], back_populates="student_profile")
    counselor = db.relationship("User", foreign_keys=[counselor_id])
    submissions = db.relationship("QuestionnaireSubmission", back_populates="student", cascade="all, delete-orphan")
    assessments = db.relationship("RiskAssessment", back_populates="student", cascade="all, delete-orphan")
    alerts = db.relationship("RiskAlert", back_populates="student", cascade="all, delete-orphan")
    followups = db.relationship("FollowUp", back_populates="student", cascade="all, delete-orphan")
    help_requests = db.relationship("HelpRequest", back_populates="student", cascade="all, delete-orphan")


class Questionnaire(TimestampMixin, db.Model):
    __tablename__ = "questionnaires"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text)
    instructions = db.Column(db.Text)
    status = db.Column(db.String(20), default="draft", nullable=False, index=True)
    start_at = db.Column(db.DateTime(timezone=True))
    end_at = db.Column(db.DateTime(timezone=True))
    target_departments = db.Column(db.JSON, default=list, nullable=False)
    target_grades = db.Column(db.JSON, default=list, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    questions = db.relationship(
        "Question",
        back_populates="questionnaire",
        cascade="all, delete-orphan",
        order_by="Question.order_no",
    )
    submissions = db.relationship("QuestionnaireSubmission", back_populates="questionnaire", cascade="all, delete-orphan")


class Question(TimestampMixin, db.Model):
    __tablename__ = "questions"

    id = db.Column(db.Integer, primary_key=True)
    questionnaire_id = db.Column(db.Integer, db.ForeignKey("questionnaires.id"), nullable=False, index=True)
    order_no = db.Column(db.Integer, nullable=False)
    text = db.Column(db.Text, nullable=False)
    question_type = db.Column(db.String(20), default="scale", nullable=False)
    category = db.Column(db.String(50), default="general", nullable=False)
    required = db.Column(db.Boolean, default=True, nullable=False)
    options = db.Column(db.JSON, default=list, nullable=False)
    scoring = db.Column(db.JSON, default=dict, nullable=False)
    critical_values = db.Column(db.JSON, default=list, nullable=False)

    questionnaire = db.relationship("Questionnaire", back_populates="questions")
    answers = db.relationship("Answer", back_populates="question")

    __table_args__ = (db.UniqueConstraint("questionnaire_id", "order_no", name="uq_question_order"),)


class QuestionnaireSubmission(TimestampMixin, db.Model):
    __tablename__ = "questionnaire_submissions"

    id = db.Column(db.Integer, primary_key=True)
    questionnaire_id = db.Column(db.Integer, db.ForeignKey("questionnaires.id"), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False, index=True)
    total_score = db.Column(db.Float, default=0, nullable=False)
    max_score = db.Column(db.Float, default=0, nullable=False)
    risk_level = db.Column(db.String(20), default="low", nullable=False)
    submitted_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    questionnaire = db.relationship("Questionnaire", back_populates="submissions")
    student = db.relationship("Student", back_populates="submissions")
    answers = db.relationship("Answer", back_populates="submission", cascade="all, delete-orphan")
    assessment = db.relationship("RiskAssessment", back_populates="submission", uselist=False)

    __table_args__ = (db.UniqueConstraint("questionnaire_id", "student_id", name="uq_questionnaire_student"),)


class Answer(TimestampMixin, db.Model):
    __tablename__ = "answers"

    id = db.Column(db.Integer, primary_key=True)
    submission_id = db.Column(db.Integer, db.ForeignKey("questionnaire_submissions.id"), nullable=False, index=True)
    question_id = db.Column(db.Integer, db.ForeignKey("questions.id"), nullable=False, index=True)
    value = db.Column(db.JSON, nullable=False)
    score = db.Column(db.Float, default=0, nullable=False)
    triggered_critical = db.Column(db.Boolean, default=False, nullable=False)

    submission = db.relationship("QuestionnaireSubmission", back_populates="answers")
    question = db.relationship("Question", back_populates="answers")

    __table_args__ = (db.UniqueConstraint("submission_id", "question_id", name="uq_submission_question"),)


class RiskAssessment(TimestampMixin, db.Model):
    __tablename__ = "risk_assessments"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False, index=True)
    submission_id = db.Column(db.Integer, db.ForeignKey("questionnaire_submissions.id"), unique=True)
    source_type = db.Column(db.String(30), nullable=False, index=True)
    source_id = db.Column(db.Integer)
    score = db.Column(db.Integer, nullable=False)
    level = db.Column(db.String(20), nullable=False, index=True)
    reasons = db.Column(db.JSON, default=list, nullable=False)
    factors = db.Column(db.JSON, default=dict, nullable=False)
    status = db.Column(db.String(20), default="system_generated", nullable=False)
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id"))
    reviewed_at = db.Column(db.DateTime(timezone=True))

    student = db.relationship("Student", back_populates="assessments")
    submission = db.relationship("QuestionnaireSubmission", back_populates="assessment")


class RiskAlert(TimestampMixin, db.Model):
    __tablename__ = "risk_alerts"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False, index=True)
    assessment_id = db.Column(db.Integer, db.ForeignKey("risk_assessments.id"), index=True)
    level = db.Column(db.String(20), nullable=False, index=True)
    title = db.Column(db.String(180), nullable=False)
    reason_summary = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(24), default="pending", nullable=False, index=True)
    assigned_to = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    due_at = db.Column(db.DateTime(timezone=True), index=True)
    resolution = db.Column(db.Text)
    closed_at = db.Column(db.DateTime(timezone=True))

    student = db.relationship("Student", back_populates="alerts")
    assessment = db.relationship("RiskAssessment")
    assignee = db.relationship("User", foreign_keys=[assigned_to])
    followups = db.relationship("FollowUp", back_populates="alert", cascade="all, delete-orphan")


class FollowUp(TimestampMixin, db.Model):
    __tablename__ = "followups"

    id = db.Column(db.Integer, primary_key=True)
    alert_id = db.Column(db.Integer, db.ForeignKey("risk_alerts.id"), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False, index=True)
    counselor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    contact_method = db.Column(db.String(30), nullable=False)
    summary = db.Column(db.Text, nullable=False)
    observed_status = db.Column(db.String(30), nullable=False)
    action = db.Column(db.String(30), nullable=False)
    next_followup_at = db.Column(db.DateTime(timezone=True), index=True)
    confidential = db.Column(db.Boolean, default=True, nullable=False)

    alert = db.relationship("RiskAlert", back_populates="followups")
    student = db.relationship("Student", back_populates="followups")
    counselor = db.relationship("User", foreign_keys=[counselor_id])


class HelpRequest(TimestampMixin, db.Model):
    __tablename__ = "help_requests"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False, index=True)
    subject = db.Column(db.String(160), nullable=False)
    content = db.Column(db.Text, nullable=False)
    urgency = db.Column(db.String(20), default="normal", nullable=False, index=True)
    preferred_contact = db.Column(db.String(30), default="phone", nullable=False)
    consent_to_contact = db.Column(db.Boolean, default=True, nullable=False)
    status = db.Column(db.String(24), default="pending", nullable=False, index=True)
    assigned_to = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    handled_at = db.Column(db.DateTime(timezone=True))
    handling_note = db.Column(db.Text)

    student = db.relationship("Student", back_populates="help_requests")
    assignee = db.relationship("User", foreign_keys=[assigned_to])


class Notification(TimestampMixin, db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    content = db.Column(db.Text, nullable=False)
    type = db.Column(db.String(30), default="info", nullable=False)
    related_type = db.Column(db.String(30))
    related_id = db.Column(db.Integer)
    read_at = db.Column(db.DateTime(timezone=True))

    user = db.relationship("User")


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    action = db.Column(db.String(80), nullable=False, index=True)
    resource_type = db.Column(db.String(50), nullable=False, index=True)
    resource_id = db.Column(db.String(50))
    detail = db.Column(db.JSON, default=dict, nullable=False)
    ip_address = db.Column(db.String(64))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    user = db.relationship("User")


class RiskRule(TimestampMixin, db.Model):
    __tablename__ = "risk_rules"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(64), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text)
    enabled = db.Column(db.Boolean, default=True, nullable=False)
    weight = db.Column(db.Integer, default=0, nullable=False)
    config = db.Column(db.JSON, default=dict, nullable=False)
    priority = db.Column(db.Integer, default=100, nullable=False)


class ResourceArticle(TimestampMixin, db.Model):
    __tablename__ = "resource_articles"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    category = db.Column(db.String(50), default="self_help", nullable=False)
    content = db.Column(db.Text, nullable=False)
    contact_info = db.Column(db.Text)
    published = db.Column(db.Boolean, default=True, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)


ROLE_LABELS: dict[str, str] = {
    "student": "学生",
    "counselor": "辅导员",
    "psychologist": "心理教师",
    "admin": "系统管理员",
}

RISK_LABELS: dict[str, str] = {
    "low": "低风险",
    "concern": "一般关注",
    "high": "重点关注",
    "urgent": "紧急复核",
}

ALERT_STATUS_LABELS: dict[str, str] = {
    "pending": "待确认",
    "confirmed": "已确认",
    "following": "跟进中",
    "referred": "转介中",
    "observing": "持续观察",
    "closed": "已关闭",
    "false_positive": "误报",
}


def safe_json(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    return value
