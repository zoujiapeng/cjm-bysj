from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta, timezone

from flask import Blueprint, jsonify, request
from sqlalchemy import or_

from .auth import (
    active_user_required,
    api_error,
    audit,
    can_access_student,
    get_current_user,
    require_fields,
    roles_required,
    student_query_for,
)
from .common import paginate, payload
from .extensions import db
from .models import (
    FollowUp,
    HelpRequest,
    Notification,
    Questionnaire,
    QuestionnaireSubmission,
    RiskAlert,
    RiskAssessment,
    Student,
    User,
    utcnow,
)
from .serializers import alert_dict, followup_dict, help_request_dict
from .services import (
    ACTIVE_ALERT_STATUSES,
    create_help_request_assessment,
    parse_datetime,
    refresh_student_risk,
)

bp = Blueprint("workflow_api", __name__, url_prefix="/api")


def _alert_query_for(user: User):
    query = RiskAlert.query.join(Student)
    if user.role == "counselor":
        query = query.filter(or_(RiskAlert.assigned_to == user.id, Student.counselor_id == user.id))
    elif user.role == "student":
        query = query.filter(Student.user_id == user.id)
    return query


def _can_manage_alert(user: User, alert: RiskAlert) -> bool:
    if user.role in {"psychologist", "admin"}:
        return True
    return user.role == "counselor" and (alert.assigned_to == user.id or alert.student.counselor_id == user.id)


def _aware(value):
    if value and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


@bp.get("/dashboard")
@active_user_required
def dashboard():
    user = get_current_user()
    now = utcnow()
    if user.role == "student":
        student = user.student_profile
        if not student:
            return jsonify(
                {
                    "role": user.role,
                    "available_questionnaires": 0,
                    "completed_questionnaires": 0,
                    "open_help_requests": 0,
                    "unread_notifications": Notification.query.filter_by(user_id=user.id, read_at=None).count(),
                    "notice": "账号尚未绑定学生档案，请联系管理员。",
                }
            )
        questionnaires = Questionnaire.query.filter_by(status="published").all()
        available = 0
        for item in questionnaires:
            start_at = _aware(item.start_at)
            end_at = _aware(item.end_at)
            if start_at and start_at > now:
                continue
            if end_at and end_at < now:
                continue
            if item.target_departments and student.department not in item.target_departments:
                continue
            if item.target_grades and student.grade not in item.target_grades:
                continue
            available += 1
        completed = QuestionnaireSubmission.query.filter_by(student_id=student.id).count()
        latest = (
            QuestionnaireSubmission.query.filter_by(student_id=student.id)
            .order_by(QuestionnaireSubmission.submitted_at.desc())
            .first()
        )
        return jsonify(
            {
                "role": user.role,
                "available_questionnaires": available,
                "completed_questionnaires": completed,
                "open_help_requests": HelpRequest.query.filter(
                    HelpRequest.student_id == student.id,
                    HelpRequest.status.in_(["pending", "contacting"]),
                ).count(),
                "unread_notifications": Notification.query.filter_by(user_id=user.id, read_at=None).count(),
                "latest_submission_at": latest.submitted_at.isoformat() if latest else None,
                "notice": "系统只提供辅助筛查，不作医学诊断。需要帮助时可主动提交求助；紧急情况下请直接联系现场支持。",
            }
        )

    students = student_query_for(user)
    alerts = _alert_query_for(user)
    open_alerts = alerts.filter(RiskAlert.status.in_(ACTIVE_ALERT_STATUSES))
    alert_items = open_alerts.all()
    level_counts = Counter(item.level for item in alert_items)
    status_counts = Counter(item.status for item in alert_items)
    overdue = sum(1 for item in alert_items if item.due_at and _aware(item.due_at) < now)

    followup_query = FollowUp.query.join(Student)
    if user.role == "counselor":
        followup_query = followup_query.filter(or_(FollowUp.counselor_id == user.id, Student.counselor_id == user.id))
    due_followups = followup_query.filter(
        FollowUp.next_followup_at.isnot(None),
        FollowUp.next_followup_at <= now + timedelta(days=1),
    ).count()

    help_query = HelpRequest.query.join(Student).filter(HelpRequest.status.in_(["pending", "contacting"]))
    if user.role == "counselor":
        help_query = help_query.filter(or_(HelpRequest.assigned_to == user.id, Student.counselor_id == user.id))

    since = now - timedelta(days=30)
    trend_rows = alerts.filter(RiskAlert.created_at >= since).all()
    trend = defaultdict(lambda: {"concern": 0, "high": 0, "urgent": 0})
    for item in trend_rows:
        day = _aware(item.created_at).date().isoformat()
        if item.level in trend[day]:
            trend[day][item.level] += 1

    recent = alerts.order_by(RiskAlert.created_at.desc()).limit(8).all()
    return jsonify(
        {
            "role": user.role,
            "student_count": students.count(),
            "open_alert_count": len(alert_items),
            "risk_levels": {key: level_counts.get(key, 0) for key in ("concern", "high", "urgent")},
            "alert_statuses": dict(status_counts),
            "pending_alerts": status_counts.get("pending", 0),
            "overdue_alerts": overdue,
            "due_followups": due_followups,
            "pending_help_requests": help_query.count(),
            "unread_notifications": Notification.query.filter_by(user_id=user.id, read_at=None).count(),
            "trend": [{"date": day, **counts} for day, counts in sorted(trend.items())],
            "recent_alerts": [alert_dict(item) for item in recent],
        }
    )


@bp.get("/alerts")
@roles_required("counselor", "psychologist", "admin")
def list_alerts():
    user = get_current_user()
    query = _alert_query_for(user)
    for field in ("level", "status"):
        value = request.args.get(field)
        if value:
            query = query.filter(getattr(RiskAlert, field) == value)
    student_id = request.args.get("student_id", type=int)
    if student_id:
        query = query.filter(RiskAlert.student_id == student_id)
    assigned_to = request.args.get("assigned_to", type=int)
    if assigned_to:
        query = query.filter(RiskAlert.assigned_to == assigned_to)
    keyword = request.args.get("q", "").strip()
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(or_(Student.name.ilike(like), Student.student_no.ilike(like), RiskAlert.title.ilike(like)))
    if request.args.get("overdue", "false").lower() == "true":
        query = query.filter(
            RiskAlert.due_at < utcnow(),
            RiskAlert.status.notin_(["closed", "false_positive"]),
        )
    query = query.order_by(
        db.case((RiskAlert.level == "urgent", 3), (RiskAlert.level == "high", 2), else_=1).desc(),
        RiskAlert.due_at.asc(),
        RiskAlert.created_at.desc(),
    )
    return paginate(query, alert_dict)


@bp.get("/alerts/<int:alert_id>")
@roles_required("counselor", "psychologist", "admin")
def get_alert(alert_id: int):
    user = get_current_user()
    alert = db.session.get(RiskAlert, alert_id)
    if not alert:
        return api_error("预警不存在", 404, "not_found")
    if not _can_manage_alert(user, alert):
        return api_error("无权查看该预警", 403, "forbidden")
    audit("alert.view", "alert", alert.id)
    db.session.commit()
    data = alert_dict(alert, detail=True)
    data["followups"] = [followup_dict(item, user) for item in sorted(alert.followups, key=lambda x: x.created_at, reverse=True)]
    return jsonify(data)


ALERT_TRANSITIONS = {
    "pending": {"confirmed", "false_positive"},
    "confirmed": {"following", "referred", "observing", "closed", "false_positive"},
    "following": {"following", "referred", "observing", "closed"},
    "referred": {"following", "observing", "closed"},
    "observing": {"following", "referred", "closed"},
    "closed": set(),
    "false_positive": set(),
}


@bp.patch("/alerts/<int:alert_id>")
@roles_required("counselor", "psychologist", "admin")
def update_alert(alert_id: int):
    user = get_current_user()
    alert = db.session.get(RiskAlert, alert_id)
    if not alert:
        return api_error("预警不存在", 404, "not_found")
    if not _can_manage_alert(user, alert):
        return api_error("无权处理该预警", 403, "forbidden")
    data = payload()
    changes = {}

    if "assigned_to" in data:
        if user.role not in {"psychologist", "admin"}:
            return api_error("只有心理教师或管理员可以重新指派", 403, "forbidden")
        assignee = db.session.get(User, data.get("assigned_to")) if data.get("assigned_to") else None
        if assignee and (not assignee.active or assignee.role not in {"counselor", "psychologist"}):
            return api_error("处理人必须是有效的辅导员或心理教师", 400, "invalid_assignee")
        changes["assigned_to"] = [alert.assigned_to, assignee.id if assignee else None]
        alert.assigned_to = assignee.id if assignee else None
        if assignee:
            db.session.add(
                Notification(
                    user_id=assignee.id,
                    title="你有一条新指派的风险预警",
                    content=f"学生：{alert.student.name}；等级：{alert.level}",
                    type=alert.level,
                    related_type="alert",
                    related_id=alert.id,
                )
            )

    if "due_at" in data:
        try:
            due_at = parse_datetime(data.get("due_at"))
        except ValueError as exc:
            return api_error(str(exc), 400, "validation_error")
        changes["due_at"] = [alert.due_at.isoformat() if alert.due_at else None, due_at.isoformat() if due_at else None]
        alert.due_at = due_at

    if "status" in data:
        new_status = data.get("status")
        allowed = ALERT_TRANSITIONS.get(alert.status, set())
        if alert.status in {"closed", "false_positive"} and user.role == "psychologist" and new_status == "confirmed":
            allowed = {"confirmed"}
        if new_status not in allowed:
            return api_error("不允许的预警状态变更", 409, "invalid_transition")
        old = alert.status
        alert.status = new_status
        changes["status"] = [old, new_status]
        if new_status in {"closed", "false_positive"}:
            resolution = str(data.get("resolution", "")).strip()
            if not resolution:
                return api_error("关闭或标记误报时必须填写处理结论", 400, "missing_resolution")
            alert.resolution = resolution
            alert.closed_at = utcnow()
        elif old in {"closed", "false_positive"}:
            alert.closed_at = None
            alert.resolution = None

    if "resolution" in data and alert.status not in {"closed", "false_positive"}:
        alert.resolution = data.get("resolution")

    audit("alert.update", "alert", alert.id, changes)
    refresh_student_risk(alert.student)
    db.session.commit()
    return jsonify(alert_dict(alert, detail=True))


@bp.get("/followups")
@roles_required("counselor", "psychologist", "admin")
def list_followups():
    user = get_current_user()
    query = FollowUp.query.join(Student)
    if user.role == "counselor":
        query = query.filter(or_(FollowUp.counselor_id == user.id, Student.counselor_id == user.id))
    student_id = request.args.get("student_id", type=int)
    if student_id:
        query = query.filter(FollowUp.student_id == student_id)
    if request.args.get("due", "false").lower() == "true":
        query = query.filter(FollowUp.next_followup_at.isnot(None), FollowUp.next_followup_at <= utcnow() + timedelta(days=1))
    query = query.order_by(FollowUp.next_followup_at.asc(), FollowUp.created_at.desc())
    return paginate(query, lambda item: followup_dict(item, user))


@bp.post("/followups")
@roles_required("counselor", "psychologist")
def create_followup():
    user = get_current_user()
    data = payload()
    error = require_fields(data, ("alert_id", "contact_method", "summary", "observed_status", "action"))
    if error:
        return error
    alert = db.session.get(RiskAlert, int(data["alert_id"]))
    if not alert:
        return api_error("预警不存在", 404, "not_found")
    if not _can_manage_alert(user, alert):
        return api_error("无权跟进该预警", 403, "forbidden")
    if alert.status in {"closed", "false_positive"}:
        return api_error("已关闭或误报的预警不能新增随访", 409, "alert_closed")

    action = str(data["action"])
    action_status = {
        "继续跟进": "following",
        "持续观察": "observing",
        "转介心理中心": "referred",
        "关闭预警": "closed",
    }
    if action not in action_status:
        return api_error("处置动作无效", 400, "invalid_action")
    try:
        next_at = parse_datetime(data.get("next_followup_at"))
    except ValueError as exc:
        return api_error(str(exc), 400, "validation_error")
    if action != "关闭预警" and not next_at:
        return api_error("未关闭预警时必须设置下次跟进时间", 400, "missing_next_followup")

    item = FollowUp(
        alert_id=alert.id,
        student_id=alert.student_id,
        counselor_id=user.id,
        contact_method=str(data["contact_method"]),
        summary=str(data["summary"]).strip(),
        observed_status=str(data["observed_status"]),
        action=action,
        next_followup_at=next_at,
        confidential=bool(data.get("confidential", True)),
    )
    db.session.add(item)
    alert.status = action_status[action]
    if user.role == "counselor":
        alert.assigned_to = user.id
    if action == "关闭预警":
        resolution = str(data.get("resolution") or data["summary"]).strip()
        alert.resolution = resolution
        alert.closed_at = utcnow()
        alert.due_at = None
    else:
        alert.due_at = next_at
    db.session.flush()
    audit("followup.create", "followup", item.id, {"alert_id": alert.id, "action": action})
    refresh_student_risk(alert.student)

    if data.get("notify_student") and alert.student.user_id:
        db.session.add(
            Notification(
                user_id=alert.student.user_id,
                title="你有一条跟进安排通知",
                content="学校老师已安排后续联系，请留意预约信息。通知不包含内部评估内容。",
                type="info",
                related_type="followup",
                related_id=item.id,
            )
        )
    db.session.commit()
    return jsonify(followup_dict(item, user)), 201


@bp.get("/help-requests")
@active_user_required
def list_help_requests():
    user = get_current_user()
    query = HelpRequest.query.join(Student)
    if user.role == "student":
        query = query.filter(Student.user_id == user.id)
    elif user.role == "counselor":
        query = query.filter(or_(HelpRequest.assigned_to == user.id, Student.counselor_id == user.id))
    status = request.args.get("status")
    if status:
        query = query.filter(HelpRequest.status == status)
    urgency = request.args.get("urgency")
    if urgency:
        query = query.filter(HelpRequest.urgency == urgency)
    query = query.order_by(
        db.case((HelpRequest.urgency == "urgent", 3), (HelpRequest.urgency == "important", 2), else_=1).desc(),
        HelpRequest.created_at.desc(),
    )
    return paginate(query, lambda item: help_request_dict(item, user))


@bp.post("/help-requests")
@roles_required("student")
def create_help_request():
    user = get_current_user()
    student = user.student_profile
    if not student:
        return api_error("当前账号未绑定学生档案", 400, "missing_student_profile")
    data = payload()
    error = require_fields(data, ("subject", "content", "urgency", "preferred_contact"))
    if error:
        return error
    urgency = str(data["urgency"])
    if urgency not in {"normal", "important", "urgent"}:
        return api_error("紧急程度无效", 400, "validation_error")
    item = HelpRequest(
        student_id=student.id,
        subject=str(data["subject"]).strip(),
        content=str(data["content"]).strip(),
        urgency=urgency,
        preferred_contact=str(data["preferred_contact"]),
        consent_to_contact=bool(data.get("consent_to_contact", True)),
        assigned_to=student.counselor_id,
    )
    db.session.add(item)
    db.session.flush()
    assessment, alert = create_help_request_assessment(item)
    audit("help_request.create", "help_request", item.id, {"urgency": urgency})
    db.session.commit()
    response = help_request_dict(item, user)
    response["message"] = "求助申请已提交。"
    response["safety_notice"] = (
        "系统消息不是紧急救援渠道。如你现在感到无法保证自身安全，请立即联系身边可信任的人、学校值班人员、当地急救或直接前往急诊。"
    )
    response["alert_created"] = bool(alert)
    return jsonify(response), 201


@bp.patch("/help-requests/<int:request_id>")
@active_user_required
def update_help_request(request_id: int):
    user = get_current_user()
    item = db.session.get(HelpRequest, request_id)
    if not item:
        return api_error("求助申请不存在", 404, "not_found")
    data = payload()
    if user.role == "student":
        if not item.student or item.student.user_id != user.id:
            return api_error("无权操作该申请", 403, "forbidden")
        if item.status != "pending" or data.get("status") != "cancelled":
            return api_error("只能撤回尚未处理的求助申请", 409, "invalid_transition")
        item.status = "cancelled"
        audit("help_request.cancel", "help_request", item.id)
        db.session.commit()
        return jsonify(help_request_dict(item, user))

    if user.role not in {"counselor", "psychologist", "admin"}:
        return api_error("无权操作该申请", 403, "forbidden")
    if user.role == "counselor" and not (
        item.assigned_to == user.id or item.student.counselor_id == user.id
    ):
        return api_error("无权处理该申请", 403, "forbidden")

    if "assigned_to" in data:
        if user.role not in {"psychologist", "admin"}:
            return api_error("只有心理教师或管理员可以重新指派", 403, "forbidden")
        assignee = db.session.get(User, data.get("assigned_to")) if data.get("assigned_to") else None
        if assignee and (not assignee.active or assignee.role not in {"counselor", "psychologist"}):
            return api_error("处理人账号无效", 400, "invalid_assignee")
        item.assigned_to = assignee.id if assignee else None

    if "status" in data:
        transitions = {
            "pending": {"contacting", "handled", "closed"},
            "contacting": {"handled", "closed"},
            "handled": {"closed", "contacting"},
            "closed": set(),
            "cancelled": set(),
        }
        new_status = data["status"]
        if new_status not in transitions.get(item.status, set()):
            return api_error("不允许的求助状态变更", 409, "invalid_transition")
        item.status = new_status
        if new_status in {"handled", "closed"}:
            item.handled_at = utcnow()
    if "handling_note" in data:
        if user.role == "admin":
            return api_error("系统管理员不能填写敏感处理记录", 403, "confidential_restriction")
        item.handling_note = str(data["handling_note"])

    audit("help_request.update", "help_request", item.id, {"status": item.status, "assigned_to": item.assigned_to})
    db.session.commit()
    return jsonify(help_request_dict(item, user))
