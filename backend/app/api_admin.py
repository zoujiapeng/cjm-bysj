from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta, timezone

from flask import Blueprint, jsonify, request
from sqlalchemy import or_

from .auth import api_error, audit, get_current_user, require_fields, roles_required, student_query_for
from .common import csv_download, int_arg, paginate, payload
from .extensions import db
from .models import (
    AuditLog,
    FollowUp,
    HelpRequest,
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
from .serializers import audit_dict, resource_dict, risk_rule_dict, user_dict
from .services import ACTIVE_ALERT_STATUSES

bp = Blueprint("admin_api", __name__, url_prefix="/api")


def _aware(value):
    if value and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _scoped_alerts(user: User):
    query = RiskAlert.query.join(Student)
    if user.role == "counselor":
        query = query.filter(or_(RiskAlert.assigned_to == user.id, Student.counselor_id == user.id))
    return query


def _scoped_followups(user: User):
    query = FollowUp.query.join(Student)
    if user.role == "counselor":
        query = query.filter(or_(FollowUp.counselor_id == user.id, Student.counselor_id == user.id))
    return query


def _scoped_help_requests(user: User):
    query = HelpRequest.query.join(Student)
    if user.role == "counselor":
        query = query.filter(or_(HelpRequest.assigned_to == user.id, Student.counselor_id == user.id))
    return query


@bp.get("/reports/overview")
@roles_required("counselor", "psychologist", "admin")
def report_overview():
    user = get_current_user()
    days = int_arg("days", 30, 7, 365)
    now = utcnow()
    since = now - timedelta(days=days)

    students = student_query_for(user).all()
    student_ids = [item.id for item in students]
    risk_distribution = Counter(item.risk_level for item in students)
    department_distribution: dict[str, Counter] = defaultdict(Counter)
    for item in students:
        department_distribution[item.department][item.risk_level] += 1

    alerts = _scoped_alerts(user).filter(RiskAlert.created_at >= since).all()
    alert_levels = Counter(item.level for item in alerts)
    alert_statuses = Counter(item.status for item in alerts)
    daily_alerts: dict[str, Counter] = defaultdict(Counter)
    overdue = 0
    for item in alerts:
        day = _aware(item.created_at).date().isoformat()
        daily_alerts[day][item.level] += 1
        if item.due_at and _aware(item.due_at) < now and item.status in ACTIVE_ALERT_STATUSES:
            overdue += 1

    response_hours = []
    close_hours = []
    for alert in alerts:
        if alert.followups:
            first = min(alert.followups, key=lambda item: item.created_at)
            response_hours.append((_aware(first.created_at) - _aware(alert.created_at)).total_seconds() / 3600)
        if alert.closed_at:
            close_hours.append((_aware(alert.closed_at) - _aware(alert.created_at)).total_seconds() / 3600)

    followups = _scoped_followups(user).filter(FollowUp.created_at >= since).all()
    help_requests = _scoped_help_requests(user).filter(HelpRequest.created_at >= since).all()

    questionnaire_stats = []
    questionnaires = Questionnaire.query.filter(Questionnaire.status.in_(["published", "closed"])).order_by(Questionnaire.created_at.desc()).limit(10).all()
    for item in questionnaires:
        eligible = [
            student
            for student in students
            if (not item.target_departments or student.department in item.target_departments)
            and (not item.target_grades or student.grade in item.target_grades)
        ]
        eligible_ids = {student.id for student in eligible}
        completed = sum(1 for submission in item.submissions if submission.student_id in eligible_ids)
        questionnaire_stats.append(
            {
                "id": item.id,
                "title": item.title,
                "status": item.status,
                "eligible": len(eligible),
                "completed": completed,
                "completion_rate": round(completed / len(eligible) * 100, 1) if eligible else 0,
            }
        )

    return jsonify(
        {
            "days": days,
            "student_count": len(students),
            "risk_distribution": {key: risk_distribution.get(key, 0) for key in ("low", "concern", "high", "urgent")},
            "department_distribution": [
                {
                    "department": department,
                    "low": counts.get("low", 0),
                    "concern": counts.get("concern", 0),
                    "high": counts.get("high", 0),
                    "urgent": counts.get("urgent", 0),
                }
                for department, counts in sorted(department_distribution.items())
            ],
            "alert_levels": {key: alert_levels.get(key, 0) for key in ("concern", "high", "urgent")},
            "alert_statuses": dict(alert_statuses),
            "daily_alerts": [
                {
                    "date": date,
                    "concern": counts.get("concern", 0),
                    "high": counts.get("high", 0),
                    "urgent": counts.get("urgent", 0),
                }
                for date, counts in sorted(daily_alerts.items())
            ],
            "overdue_alerts": overdue,
            "followup_count": len(followups),
            "help_request_count": len(help_requests),
            "average_first_response_hours": round(sum(response_hours) / len(response_hours), 1) if response_hours else None,
            "average_close_hours": round(sum(close_hours) / len(close_hours), 1) if close_hours else None,
            "questionnaires": questionnaire_stats,
        }
    )


@bp.get("/reports/export")
@roles_required("counselor", "psychologist", "admin")
def export_report():
    user = get_current_user()
    report_type = request.args.get("type", "alerts")
    if report_type == "students":
        items = student_query_for(user).order_by(Student.student_no).all()
        headers = ["学号", "姓名", "学院", "专业", "年级", "班级", "风险等级", "风险分", "最近评估时间"]
        rows = [
            [
                item.student_no,
                item.name,
                item.department,
                item.major,
                item.grade,
                item.class_name,
                item.risk_level,
                item.risk_score,
                item.last_assessed_at.isoformat() if item.last_assessed_at else "",
            ]
            for item in items
        ]
    elif report_type == "followups":
        items = _scoped_followups(user).order_by(FollowUp.created_at.desc()).all()
        headers = ["学生", "学号", "预警编号", "记录人", "联系方式", "观察状态", "处置动作", "下次跟进", "记录时间", "沟通摘要"]
        rows = [
            [
                item.student.name,
                item.student.student_no,
                item.alert_id,
                item.counselor.full_name,
                item.contact_method,
                item.observed_status,
                item.action,
                item.next_followup_at.isoformat() if item.next_followup_at else "",
                item.created_at.isoformat(),
                item.summary if user.role in {"counselor", "psychologist"} else "[敏感内容已隐藏]",
            ]
            for item in items
        ]
    elif report_type == "help_requests":
        items = _scoped_help_requests(user).order_by(HelpRequest.created_at.desc()).all()
        headers = ["学生", "学号", "主题", "紧急程度", "状态", "处理人", "提交时间", "内容"]
        rows = [
            [
                item.student.name,
                item.student.student_no,
                item.subject,
                item.urgency,
                item.status,
                item.assignee.full_name if item.assignee else "",
                item.created_at.isoformat(),
                item.content if user.role in {"counselor", "psychologist"} else "[敏感内容已隐藏]",
            ]
            for item in items
        ]
    else:
        items = _scoped_alerts(user).order_by(RiskAlert.created_at.desc()).all()
        headers = ["预警编号", "学号", "学生", "学院", "班级", "等级", "状态", "处理人", "处理期限", "创建时间", "预警原因"]
        rows = [
            [
                item.id,
                item.student.student_no,
                item.student.name,
                item.student.department,
                item.student.class_name,
                item.level,
                item.status,
                item.assignee.full_name if item.assignee else "",
                item.due_at.isoformat() if item.due_at else "",
                item.created_at.isoformat(),
                item.reason_summary,
            ]
            for item in items
        ]
        report_type = "alerts"
    audit("report.export", "report", detail={"type": report_type, "count": len(rows)})
    db.session.commit()
    return csv_download(f"{report_type}.csv", headers, rows)


@bp.get("/users")
@roles_required("psychologist", "admin")
def list_users():
    query = User.query
    role = request.args.get("role")
    if role:
        query = query.filter(User.role == role)
    if request.args.get("active") in {"true", "false"}:
        query = query.filter(User.active.is_(request.args.get("active") == "true"))
    keyword = request.args.get("q", "").strip()
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(or_(User.username.ilike(like), User.full_name.ilike(like)))
    return paginate(query.order_by(User.role, User.username), user_dict)


@bp.post("/users")
@roles_required("admin")
def create_user():
    data = payload()
    error = require_fields(data, ("username", "full_name", "role", "password"))
    if error:
        return error
    role = str(data["role"])
    if role not in {"counselor", "psychologist", "admin"}:
        return api_error("学生账号请通过学生管理创建", 400, "invalid_role")
    username = str(data["username"]).strip()
    if User.query.filter_by(username=username).first():
        return api_error("用户名已存在", 409, "duplicate_username")
    password = str(data["password"])
    if len(password) < 8:
        return api_error("初始密码至少 8 位", 400, "weak_password")
    item = User(
        username=username,
        full_name=str(data["full_name"]).strip(),
        role=role,
        phone=data.get("phone"),
        email=data.get("email"),
        active=True,
        must_change_password=True,
    )
    item.set_password(password)
    db.session.add(item)
    db.session.flush()
    audit("user.create", "user", item.id, {"role": role})
    db.session.commit()
    return jsonify(user_dict(item)), 201


@bp.patch("/users/<int:user_id>")
@roles_required("admin")
def update_user(user_id: int):
    actor = get_current_user()
    item = db.session.get(User, user_id)
    if not item:
        return api_error("用户不存在", 404, "not_found")
    data = payload()
    if item.id == actor.id and data.get("active") is False:
        return api_error("不能停用当前登录账号", 409, "cannot_disable_self")
    if item.id == actor.id and data.get("role") and data.get("role") != item.role:
        return api_error("不能修改当前登录账号的角色", 409, "cannot_change_self_role")
    changes = []
    for field in ("full_name", "phone", "email", "active"):
        if field in data:
            setattr(item, field, data[field])
            changes.append(field)
    if "role" in data:
        role = data["role"]
        if role not in {"counselor", "psychologist", "admin"} or item.role == "student":
            return api_error("角色变更无效", 400, "invalid_role")
        item.role = role
        changes.append("role")
    temporary_password = None
    if data.get("reset_password"):
        temporary_password = str(data.get("new_password") or "Reset123!")
        if len(temporary_password) < 8:
            return api_error("重置密码至少 8 位", 400, "weak_password")
        item.set_password(temporary_password)
        item.must_change_password = True
        changes.append("password")
    audit("user.update", "user", item.id, {"changed_fields": changes})
    db.session.commit()
    result = user_dict(item)
    if temporary_password:
        result["temporary_password"] = temporary_password
    return jsonify(result)


@bp.get("/risk-rules")
@roles_required("psychologist", "admin")
def list_rules():
    items = RiskRule.query.order_by(RiskRule.priority, RiskRule.id).all()
    return jsonify({"items": [risk_rule_dict(item) for item in items]})


@bp.patch("/risk-rules/<int:rule_id>")
@roles_required("psychologist", "admin")
def update_rule(rule_id: int):
    item = db.session.get(RiskRule, rule_id)
    if not item:
        return api_error("规则不存在", 404, "not_found")
    data = payload()
    if "enabled" in data:
        item.enabled = bool(data["enabled"])
    if "weight" in data:
        try:
            weight = int(data["weight"])
        except (TypeError, ValueError):
            return api_error("规则权重必须是整数", 400, "validation_error")
        if not 0 <= weight <= 100:
            return api_error("规则权重必须在 0 到 100 之间", 400, "validation_error")
        item.weight = weight
    if "config" in data:
        if not isinstance(data["config"], dict):
            return api_error("规则配置必须是 JSON 对象", 400, "validation_error")
        if item.code == "level_thresholds":
            config = data["config"]
            try:
                concern, high, urgent = int(config["concern"]), int(config["high"]), int(config["urgent"])
            except (KeyError, TypeError, ValueError):
                return api_error("等级阈值必须包含 concern、high、urgent 三个整数", 400, "validation_error")
            if not 0 <= concern < high < urgent <= 100:
                return api_error("等级阈值必须满足 0 ≤ concern < high < urgent ≤ 100", 400, "validation_error")
        item.config = data["config"]
    audit("risk_rule.update", "risk_rule", item.id, {"code": item.code})
    db.session.commit()
    return jsonify(risk_rule_dict(item))


@bp.post("/resources")
@roles_required("psychologist", "admin")
def create_resource():
    user = get_current_user()
    data = payload()
    error = require_fields(data, ("title", "content"))
    if error:
        return error
    item = ResourceArticle(
        title=str(data["title"]).strip(),
        category=str(data.get("category") or "self_help"),
        content=str(data["content"]).strip(),
        contact_info=data.get("contact_info"),
        published=bool(data.get("published", True)),
        created_by=user.id,
    )
    db.session.add(item)
    db.session.flush()
    audit("resource.create", "resource", item.id)
    db.session.commit()
    return jsonify(resource_dict(item)), 201


@bp.patch("/resources/<int:resource_id>")
@roles_required("psychologist", "admin")
def update_resource(resource_id: int):
    item = db.session.get(ResourceArticle, resource_id)
    if not item:
        return api_error("资源不存在", 404, "not_found")
    data = payload()
    for field in ("title", "category", "content", "contact_info", "published"):
        if field in data:
            setattr(item, field, data[field])
    audit("resource.update", "resource", item.id)
    db.session.commit()
    return jsonify(resource_dict(item))


@bp.get("/audit-logs")
@roles_required("psychologist", "admin")
def list_audit_logs():
    query = AuditLog.query
    for field in ("action", "resource_type"):
        value = request.args.get(field)
        if value:
            query = query.filter(getattr(AuditLog, field) == value)
    user_id = request.args.get("user_id", type=int)
    if user_id:
        query = query.filter(AuditLog.user_id == user_id)
    keyword = request.args.get("q", "").strip()
    if keyword:
        like = f"%{keyword}%"
        query = query.outerjoin(User).filter(or_(User.full_name.ilike(like), AuditLog.resource_id.ilike(like)))
    return paginate(query.order_by(AuditLog.created_at.desc()), audit_dict)


@bp.get("/system/overview")
@roles_required("admin")
def system_overview():
    return jsonify(
        {
            "users": User.query.count(),
            "active_users": User.query.filter_by(active=True).count(),
            "students": Student.query.count(),
            "questionnaires": Questionnaire.query.count(),
            "submissions": QuestionnaireSubmission.query.count(),
            "assessments": RiskAssessment.query.count(),
            "alerts": RiskAlert.query.count(),
            "open_alerts": RiskAlert.query.filter(RiskAlert.status.in_(ACTIVE_ALERT_STATUSES)).count(),
            "audit_logs": AuditLog.query.count(),
            "server_time": utcnow().isoformat(),
        }
    )
