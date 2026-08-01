from __future__ import annotations

from datetime import timezone
from typing import Any

from .auth import can_view_confidential_followup
from .models import (
    ALERT_STATUS_LABELS,
    RISK_LABELS,
    ROLE_LABELS,
    AuditLog,
    FollowUp,
    HelpRequest,
    Notification,
    Questionnaire,
    QuestionnaireSubmission,
    ResourceArticle,
    RiskAlert,
    RiskAssessment,
    RiskRule,
    Student,
    User,
    utcnow,
)


def iso(value) -> str | None:
    return value.isoformat() if value else None


def user_dict(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "role_label": ROLE_LABELS.get(user.role, user.role),
        "phone": user.phone,
        "email": user.email,
        "active": user.active,
        "must_change_password": user.must_change_password,
        "last_login_at": iso(user.last_login_at),
        "created_at": iso(user.created_at),
    }


def student_dict(student: Student, viewer: User, *, detail: bool = False) -> dict[str, Any]:
    data = {
        "id": student.id,
        "student_no": student.student_no,
        "name": student.name,
        "gender": student.gender,
        "department": student.department,
        "major": student.major,
        "grade": student.grade,
        "class_name": student.class_name,
        "status": student.status,
        "counselor_id": student.counselor_id,
        "counselor_name": student.counselor.full_name if student.counselor else None,
        "created_at": iso(student.created_at),
    }
    if viewer.role != "student":
        data.update(
            {
                "risk_level": student.risk_level,
                "risk_label": RISK_LABELS.get(student.risk_level, student.risk_level),
                "risk_score": student.risk_score,
                "last_assessed_at": iso(student.last_assessed_at),
            }
        )
    if detail:
        data.update(
            {
                "phone": student.phone,
                "email": student.email,
                "emergency_contact": student.emergency_contact if viewer.role in {"counselor", "psychologist"} else None,
                "emergency_phone": student.emergency_phone if viewer.role in {"counselor", "psychologist"} else None,
                "user_id": student.user_id,
            }
        )
    return data


def questionnaire_dict(questionnaire: Questionnaire, viewer: User, *, include_questions: bool = False) -> dict[str, Any]:
    data = {
        "id": questionnaire.id,
        "title": questionnaire.title,
        "description": questionnaire.description,
        "instructions": questionnaire.instructions,
        "status": questionnaire.status,
        "start_at": iso(questionnaire.start_at),
        "end_at": iso(questionnaire.end_at),
        "target_departments": questionnaire.target_departments or [],
        "target_grades": questionnaire.target_grades or [],
        "question_count": len(questionnaire.questions),
        "submission_count": len(questionnaire.submissions) if viewer.role != "student" else None,
        "created_at": iso(questionnaire.created_at),
    }
    if include_questions:
        questions = []
        for question in questionnaire.questions:
            item = {
                "id": question.id,
                "order_no": question.order_no,
                "text": question.text,
                "question_type": question.question_type,
                "category": question.category,
                "required": question.required,
                "options": question.options or [],
            }
            if viewer.role != "student":
                item["scoring"] = question.scoring or {}
                item["critical_values"] = question.critical_values or []
            questions.append(item)
        data["questions"] = questions
    return data


def submission_dict(submission: QuestionnaireSubmission, viewer: User, *, include_answers: bool = False) -> dict[str, Any]:
    data = {
        "id": submission.id,
        "questionnaire_id": submission.questionnaire_id,
        "questionnaire_title": submission.questionnaire.title if submission.questionnaire else None,
        "student_id": submission.student_id,
        "student_name": submission.student.name if submission.student and viewer.role != "student" else None,
        "submitted_at": iso(submission.submitted_at),
    }
    if viewer.role == "student":
        data["support_message"] = (
            "已提交。系统结果仅用于辅助筛查；如当前感到无法保证自身安全，请立即联系可信任的人、学校心理中心或当地紧急服务。"
        )
    else:
        data.update(
            {
                "total_score": submission.total_score,
                "max_score": submission.max_score,
                "risk_level": submission.risk_level,
                "risk_label": RISK_LABELS.get(submission.risk_level, submission.risk_level),
            }
        )
    if include_answers:
        data["answers"] = [
            {
                "question_id": answer.question_id,
                "question_order": answer.question.order_no,
                "question_text": answer.question.text,
                "value": answer.value,
                "score": answer.score if viewer.role != "student" else None,
                "triggered_critical": answer.triggered_critical if viewer.role != "student" else None,
            }
            for answer in submission.answers
        ]
    return data


def assessment_dict(assessment: RiskAssessment) -> dict[str, Any]:
    return {
        "id": assessment.id,
        "student_id": assessment.student_id,
        "source_type": assessment.source_type,
        "source_id": assessment.source_id,
        "score": assessment.score,
        "level": assessment.level,
        "level_label": RISK_LABELS.get(assessment.level, assessment.level),
        "reasons": assessment.reasons or [],
        "factors": assessment.factors or {},
        "status": assessment.status,
        "reviewed_by": assessment.reviewed_by,
        "reviewed_at": iso(assessment.reviewed_at),
        "created_at": iso(assessment.created_at),
    }


def alert_dict(alert: RiskAlert, *, detail: bool = False) -> dict[str, Any]:
    data = {
        "id": alert.id,
        "student_id": alert.student_id,
        "student_no": alert.student.student_no if alert.student else None,
        "student_name": alert.student.name if alert.student else None,
        "department": alert.student.department if alert.student else None,
        "class_name": alert.student.class_name if alert.student else None,
        "level": alert.level,
        "level_label": RISK_LABELS.get(alert.level, alert.level),
        "title": alert.title,
        "reason_summary": alert.reason_summary,
        "status": alert.status,
        "status_label": ALERT_STATUS_LABELS.get(alert.status, alert.status),
        "assigned_to": alert.assigned_to,
        "assignee_name": alert.assignee.full_name if alert.assignee else None,
        "due_at": iso(alert.due_at),
        "closed_at": iso(alert.closed_at),
        "created_at": iso(alert.created_at),
        "updated_at": iso(alert.updated_at),
        "overdue": bool(
            alert.due_at
            and (alert.due_at if alert.due_at.tzinfo else alert.due_at.replace(tzinfo=timezone.utc)) < utcnow()
            and not alert.closed_at
            and alert.status not in {"closed", "false_positive"}
        ),
    }
    if detail:
        data["resolution"] = alert.resolution
        data["assessment"] = assessment_dict(alert.assessment) if alert.assessment else None
        data["followup_count"] = len(alert.followups)
    return data


def followup_dict(followup: FollowUp, viewer: User) -> dict[str, Any]:
    can_view = not followup.confidential or can_view_confidential_followup(
        viewer,
        followup.student,
        author_id=followup.counselor_id,
    )
    return {
        "id": followup.id,
        "alert_id": followup.alert_id,
        "student_id": followup.student_id,
        "student_name": followup.student.name if followup.student else None,
        "counselor_id": followup.counselor_id,
        "counselor_name": followup.counselor.full_name if followup.counselor else None,
        "contact_method": followup.contact_method,
        "summary": followup.summary if can_view else "[敏感内容已隐藏，仅负责辅导员和心理教师可查看]",
        "observed_status": followup.observed_status,
        "action": followup.action,
        "next_followup_at": iso(followup.next_followup_at),
        "confidential": followup.confidential,
        "redacted": not can_view,
        "created_at": iso(followup.created_at),
    }


def help_request_dict(item: HelpRequest, viewer: User) -> dict[str, Any]:
    can_view_content = viewer.role == "student" or viewer.role in {"counselor", "psychologist"}
    return {
        "id": item.id,
        "student_id": item.student_id,
        "student_name": item.student.name if item.student and viewer.role != "student" else None,
        "student_no": item.student.student_no if item.student and viewer.role != "student" else None,
        "subject": item.subject,
        "content": item.content if can_view_content else "[求助内容已隐藏]",
        "urgency": item.urgency,
        "preferred_contact": item.preferred_contact,
        "consent_to_contact": item.consent_to_contact,
        "status": item.status,
        "assigned_to": item.assigned_to,
        "assignee_name": item.assignee.full_name if item.assignee else None,
        "handled_at": iso(item.handled_at),
        "handling_note": item.handling_note if can_view_content else None,
        "created_at": iso(item.created_at),
    }


def notification_dict(item: Notification) -> dict[str, Any]:
    return {
        "id": item.id,
        "title": item.title,
        "content": item.content,
        "type": item.type,
        "related_type": item.related_type,
        "related_id": item.related_id,
        "read_at": iso(item.read_at),
        "created_at": iso(item.created_at),
    }


def risk_rule_dict(rule: RiskRule) -> dict[str, Any]:
    return {
        "id": rule.id,
        "code": rule.code,
        "name": rule.name,
        "description": rule.description,
        "enabled": rule.enabled,
        "weight": rule.weight,
        "config": rule.config or {},
        "priority": rule.priority,
        "updated_at": iso(rule.updated_at),
    }


def resource_dict(item: ResourceArticle) -> dict[str, Any]:
    return {
        "id": item.id,
        "title": item.title,
        "category": item.category,
        "content": item.content,
        "contact_info": item.contact_info,
        "published": item.published,
        "created_at": iso(item.created_at),
        "updated_at": iso(item.updated_at),
    }


def audit_dict(item: AuditLog) -> dict[str, Any]:
    return {
        "id": item.id,
        "user_id": item.user_id,
        "user_name": item.user.full_name if item.user else None,
        "action": item.action,
        "resource_type": item.resource_type,
        "resource_id": item.resource_id,
        "detail": item.detail or {},
        "ip_address": item.ip_address,
        "created_at": iso(item.created_at),
    }
