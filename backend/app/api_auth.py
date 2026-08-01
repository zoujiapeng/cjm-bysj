from __future__ import annotations

import re

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import create_access_token

from .auth import active_user_required, api_error, audit, get_current_user
from .common import payload
from .extensions import db
from .models import Notification, ResourceArticle, User, utcnow
from .serializers import notification_dict, resource_dict, user_dict

bp = Blueprint("auth_api", __name__, url_prefix="/api")


@bp.get("/health")
def health():
    try:
        db.session.execute(db.text("SELECT 1"))
        database = "ok"
    except Exception:
        database = "error"
    return jsonify(
        {
            "status": "ok" if database == "ok" else "degraded",
            "app": current_app.config.get("APP_NAME"),
            "database": database,
        }
    )


@bp.post("/auth/login")
def login():
    data = payload()
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    if not username or not password:
        return api_error("请输入用户名和密码", 400, "validation_error")

    user = User.query.filter_by(username=username).first()
    if not user or not user.active or not user.check_password(password):
        audit(
            "auth.login_failed",
            "user",
            user.id if user else None,
            {"username": username},
            user=user,
        )
        db.session.commit()
        return api_error("用户名或密码错误", 401, "invalid_credentials")

    user.last_login_at = utcnow()
    audit("auth.login", "user", user.id, user=user)
    db.session.commit()
    token = create_access_token(
        identity=str(user.id),
        additional_claims={"role": user.role, "name": user.full_name},
    )
    return jsonify({"access_token": token, "user": user_dict(user)})


@bp.get("/auth/me")
@active_user_required
def me():
    user = get_current_user()
    profile = user_dict(user)
    if user.role == "student" and user.student_profile:
        profile["student_id"] = user.student_profile.id
        profile["student_no"] = user.student_profile.student_no
    return jsonify(profile)


def _valid_password(password: str) -> bool:
    return len(password) >= 8 and bool(re.search(r"[A-Za-z]", password)) and bool(re.search(r"\d", password))


@bp.post("/auth/change-password")
@active_user_required
def change_password():
    user = get_current_user()
    data = payload()
    old_password = str(data.get("old_password", ""))
    new_password = str(data.get("new_password", ""))
    if not user.check_password(old_password):
        return api_error("原密码不正确", 400, "invalid_old_password")
    if not _valid_password(new_password):
        return api_error("新密码至少 8 位，且同时包含字母和数字", 400, "weak_password")
    if old_password == new_password:
        return api_error("新密码不能与原密码相同", 400, "same_password")
    user.set_password(new_password)
    user.must_change_password = False
    audit("auth.change_password", "user", user.id)
    db.session.commit()
    return jsonify({"message": "密码修改成功"})


@bp.get("/notifications")
@active_user_required
def notifications():
    user = get_current_user()
    unread_only = str(request.args.get("unread", "false")).lower() == "true"
    query = Notification.query.filter_by(user_id=user.id)
    if unread_only:
        query = query.filter(Notification.read_at.is_(None))
    items = query.order_by(Notification.created_at.desc()).limit(100).all()
    return jsonify(
        {
            "items": [notification_dict(item) for item in items],
            "unread_count": Notification.query.filter_by(user_id=user.id, read_at=None).count(),
        }
    )


@bp.patch("/notifications/<int:notification_id>/read")
@active_user_required
def read_notification(notification_id: int):
    user = get_current_user()
    item = Notification.query.filter_by(id=notification_id, user_id=user.id).first()
    if not item:
        return api_error("通知不存在", 404, "not_found")
    if not item.read_at:
        item.read_at = utcnow()
        db.session.commit()
    return jsonify(notification_dict(item))


@bp.patch("/notifications/read-all")
@active_user_required
def read_all_notifications():
    user = get_current_user()
    now = utcnow()
    Notification.query.filter_by(user_id=user.id, read_at=None).update({"read_at": now})
    db.session.commit()
    return jsonify({"message": "已全部标记为已读"})


@bp.get("/resources")
def resources():
    items = ResourceArticle.query.filter_by(published=True).order_by(ResourceArticle.category, ResourceArticle.created_at.desc()).all()
    return jsonify({"items": [resource_dict(item) for item in items]})
