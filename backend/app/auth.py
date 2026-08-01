from __future__ import annotations

from functools import wraps
from typing import Callable, Iterable

from flask import g, jsonify, request
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from .extensions import db
from .models import AuditLog, Student, User


def api_error(message: str, status: int = 400, code: str = "bad_request"):
    return jsonify({"message": message, "code": code}), status


def get_current_user() -> User | None:
    if hasattr(g, "current_user"):
        return g.current_user
    identity = get_jwt_identity()
    if identity is None:
        return None
    try:
        user_id = int(identity)
    except (TypeError, ValueError):
        return None
    g.current_user = db.session.get(User, user_id)
    return g.current_user


def active_user_required(view: Callable):
    @wraps(view)
    def wrapped(*args, **kwargs):
        verify_jwt_in_request()
        user = get_current_user()
        if not user or not user.active:
            return api_error("账号不存在或已停用", 401, "inactive_user")
        return view(*args, **kwargs)

    return wrapped


def roles_required(*roles: str):
    allowed = set(roles)

    def decorator(view: Callable):
        @wraps(view)
        def wrapped(*args, **kwargs):
            verify_jwt_in_request()
            user = get_current_user()
            if not user or not user.active:
                return api_error("账号不存在或已停用", 401, "inactive_user")
            if user.role not in allowed:
                return api_error("无权执行该操作", 403, "forbidden")
            return view(*args, **kwargs)

        return wrapped

    return decorator


def student_query_for(user: User):
    query = Student.query
    if user.role == "student":
        return query.filter(Student.user_id == user.id)
    if user.role == "counselor":
        return query.filter(Student.counselor_id == user.id)
    return query


def can_access_student(user: User, student: Student) -> bool:
    if user.role in {"psychologist", "admin"}:
        return True
    if user.role == "counselor":
        return student.counselor_id == user.id
    return student.user_id == user.id


def can_view_confidential_followup(user: User, student: Student, author_id: int | None = None) -> bool:
    if user.role == "psychologist":
        return True
    if user.role == "counselor":
        return student.counselor_id == user.id or author_id == user.id
    return False


def audit(
    action: str,
    resource_type: str,
    resource_id: int | str | None = None,
    detail: dict | None = None,
    *,
    user: User | None = None,
    commit: bool = False,
) -> AuditLog:
    if user is None:
        try:
            user = get_current_user()
        except Exception:
            user = None
    log = AuditLog(
        user_id=user.id if user else None,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        detail=detail or {},
        ip_address=(request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip() if request else None),
    )
    db.session.add(log)
    if commit:
        db.session.commit()
    return log


def require_fields(payload: dict, fields: Iterable[str]):
    missing = [field for field in fields if payload.get(field) in (None, "")]
    if missing:
        return api_error(f"缺少必填字段：{', '.join(missing)}", 400, "validation_error")
    return None
