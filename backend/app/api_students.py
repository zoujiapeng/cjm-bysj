from __future__ import annotations

import csv
import io
from datetime import timezone

from flask import Blueprint, jsonify, request
from openpyxl import load_workbook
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
from .common import as_bool, csv_download, paginate, payload
from .extensions import db
from .models import (
    FollowUp,
    HelpRequest,
    Question,
    Questionnaire,
    QuestionnaireSubmission,
    RiskAlert,
    RiskAssessment,
    Student,
    User,
    utcnow,
)
from .serializers import (
    alert_dict,
    assessment_dict,
    followup_dict,
    help_request_dict,
    questionnaire_dict,
    student_dict,
    submission_dict,
)
from .services import create_manual_assessment, create_submission, parse_datetime

bp = Blueprint("student_api", __name__, url_prefix="/api")


def _find_student_or_404(student_id: int):
    user = get_current_user()
    student = db.session.get(Student, student_id)
    if not student:
        return None, api_error("学生不存在", 404, "not_found")
    if not can_access_student(user, student):
        return None, api_error("无权查看该学生", 403, "forbidden")
    return student, None


def _valid_counselor(counselor_id):
    if not counselor_id:
        return None
    user = db.session.get(User, int(counselor_id))
    return user if user and user.active and user.role == "counselor" else None


@bp.get("/students")
@active_user_required
def list_students():
    user = get_current_user()
    query = student_query_for(user)
    keyword = request.args.get("q", "").strip()
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(or_(Student.student_no.ilike(like), Student.name.ilike(like), Student.class_name.ilike(like)))
    for field in ("department", "grade", "class_name", "status"):
        value = request.args.get(field)
        if value:
            query = query.filter(getattr(Student, field) == value)
    risk_level = request.args.get("risk_level")
    if risk_level and user.role != "student":
        query = query.filter(Student.risk_level == risk_level)
    counselor_id = request.args.get("counselor_id", type=int)
    if counselor_id and user.role in {"psychologist", "admin"}:
        query = query.filter(Student.counselor_id == counselor_id)
    query = query.order_by(Student.risk_score.desc(), Student.student_no)
    return paginate(query, lambda item: student_dict(item, user))


@bp.post("/students")
@roles_required("psychologist", "admin")
def create_student():
    user = get_current_user()
    data = payload()
    error = require_fields(data, ("student_no", "name", "department"))
    if error:
        return error
    student_no = str(data["student_no"]).strip()
    if Student.query.filter_by(student_no=student_no).first():
        return api_error("学号已存在", 409, "duplicate_student_no")

    counselor = _valid_counselor(data.get("counselor_id"))
    if data.get("counselor_id") and not counselor:
        return api_error("指定的辅导员不存在或账号无效", 400, "invalid_counselor")

    account = None
    temporary_password = None
    if as_bool(data.get("create_account"), False):
        username = str(data.get("username") or student_no).strip()
        if User.query.filter_by(username=username).first():
            return api_error("登录用户名已存在", 409, "duplicate_username")
        temporary_password = str(data.get("temporary_password") or "Student123!")
        account = User(
            username=username,
            full_name=str(data["name"]).strip(),
            role="student",
            phone=data.get("phone"),
            email=data.get("email"),
            must_change_password=True,
        )
        account.set_password(temporary_password)
        db.session.add(account)
        db.session.flush()

    student = Student(
        student_no=student_no,
        name=str(data["name"]).strip(),
        gender=data.get("gender"),
        department=str(data["department"]).strip(),
        major=data.get("major"),
        grade=data.get("grade"),
        class_name=data.get("class_name"),
        phone=data.get("phone"),
        email=data.get("email"),
        emergency_contact=data.get("emergency_contact"),
        emergency_phone=data.get("emergency_phone"),
        status=data.get("status", "active"),
        counselor_id=counselor.id if counselor else None,
        user_id=account.id if account else None,
    )
    db.session.add(student)
    db.session.flush()
    audit("student.create", "student", student.id, {"student_no": student.student_no})
    db.session.commit()
    result = student_dict(student, user, detail=True)
    if account:
        result["account_username"] = account.username
        result["temporary_password"] = temporary_password
    return jsonify(result), 201


@bp.get("/students/<int:student_id>")
@active_user_required
def get_student(student_id: int):
    user = get_current_user()
    student, error = _find_student_or_404(student_id)
    if error:
        return error
    return jsonify(student_dict(student, user, detail=True))


@bp.patch("/students/<int:student_id>")
@roles_required("counselor", "psychologist", "admin")
def update_student(student_id: int):
    user = get_current_user()
    student, error = _find_student_or_404(student_id)
    if error:
        return error
    data = payload()
    counselor_fields = {"phone", "email", "emergency_contact", "emergency_phone", "status"}
    admin_fields = counselor_fields | {"name", "gender", "department", "major", "grade", "class_name", "counselor_id"}
    allowed = counselor_fields if user.role == "counselor" else admin_fields
    changed = []
    for field in allowed:
        if field not in data:
            continue
        if field == "counselor_id":
            counselor = _valid_counselor(data[field])
            if data[field] and not counselor:
                return api_error("指定的辅导员不存在或账号无效", 400, "invalid_counselor")
            value = counselor.id if counselor else None
        else:
            value = data[field]
        if getattr(student, field) != value:
            setattr(student, field, value)
            changed.append(field)
    audit("student.update", "student", student.id, {"changed_fields": changed})
    db.session.commit()
    return jsonify(student_dict(student, user, detail=True))


def _read_import_rows(file_storage) -> list[dict]:
    filename = (file_storage.filename or "").lower()
    content = file_storage.read()
    if filename.endswith(".csv"):
        text = content.decode("utf-8-sig")
        return [dict(row) for row in csv.DictReader(io.StringIO(text))]
    if filename.endswith(".xlsx"):
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sheet = workbook.active
        values = list(sheet.iter_rows(values_only=True))
        if not values:
            return []
        headers = [str(value or "").strip() for value in values[0]]
        return [dict(zip(headers, row)) for row in values[1:]]
    raise ValueError("仅支持 .csv 或 .xlsx 文件")


IMPORT_COLUMNS = {
    "student_no": ["student_no", "学号"],
    "name": ["name", "姓名"],
    "gender": ["gender", "性别"],
    "department": ["department", "学院"],
    "major": ["major", "专业"],
    "grade": ["grade", "年级"],
    "class_name": ["class_name", "班级"],
    "phone": ["phone", "手机", "联系电话"],
    "email": ["email", "邮箱"],
    "counselor_username": ["counselor_username", "辅导员用户名"],
}


def _pick(row: dict, field: str):
    for name in IMPORT_COLUMNS[field]:
        if name in row and row[name] not in (None, ""):
            return str(row[name]).strip()
    return None


@bp.post("/students/import")
@roles_required("psychologist", "admin")
def import_students():
    user = get_current_user()
    uploaded = request.files.get("file")
    if not uploaded:
        return api_error("请选择导入文件", 400, "missing_file")
    try:
        rows = _read_import_rows(uploaded)
    except (ValueError, UnicodeDecodeError) as exc:
        return api_error(str(exc), 400, "invalid_file")

    update_existing = as_bool(request.form.get("update_existing"), False)
    create_accounts = as_bool(request.form.get("create_accounts"), False)
    default_counselor = None
    default_username = request.form.get("default_counselor_username")
    if default_username:
        default_counselor = User.query.filter_by(username=default_username, role="counselor", active=True).first()
        if not default_counselor:
            return api_error("默认辅导员用户名无效", 400, "invalid_counselor")

    imported = 0
    updated = 0
    skipped = 0
    errors: list[dict] = []
    generated_accounts: list[dict] = []
    seen_numbers: set[str] = set()

    for index, row in enumerate(rows, start=2):
        student_no = _pick(row, "student_no")
        name = _pick(row, "name")
        department = _pick(row, "department")
        if not student_no or not name or not department:
            errors.append({"row": index, "message": "缺少学号、姓名或学院"})
            continue
        if student_no in seen_numbers:
            errors.append({"row": index, "message": "文件内学号重复"})
            continue
        seen_numbers.add(student_no)
        existing = Student.query.filter_by(student_no=student_no).first()
        if existing and not update_existing:
            skipped += 1
            continue

        counselor = default_counselor
        counselor_username = _pick(row, "counselor_username")
        if counselor_username:
            counselor = User.query.filter_by(username=counselor_username, role="counselor", active=True).first()
            if not counselor:
                errors.append({"row": index, "message": f"辅导员用户名 {counselor_username} 无效"})
                continue

        values = {
            "name": name,
            "gender": _pick(row, "gender"),
            "department": department,
            "major": _pick(row, "major"),
            "grade": _pick(row, "grade"),
            "class_name": _pick(row, "class_name"),
            "phone": _pick(row, "phone"),
            "email": _pick(row, "email"),
            "counselor_id": counselor.id if counselor else None,
        }
        if existing:
            for key, value in values.items():
                if value is not None:
                    setattr(existing, key, value)
            updated += 1
            continue

        account = None
        if create_accounts:
            if User.query.filter_by(username=student_no).first():
                errors.append({"row": index, "message": "同名登录账号已存在，学生未导入"})
                continue
            account = User(username=student_no, full_name=name, role="student", must_change_password=True)
            account.set_password("Student123!")
            db.session.add(account)
            db.session.flush()
            generated_accounts.append({"student_no": student_no, "username": student_no, "temporary_password": "Student123!"})
        db.session.add(Student(student_no=student_no, user_id=account.id if account else None, **values))
        imported += 1

    audit(
        "student.import",
        "student",
        detail={"imported": imported, "updated": updated, "skipped": skipped, "errors": len(errors)},
    )
    db.session.commit()
    return jsonify(
        {
            "imported": imported,
            "updated": updated,
            "skipped": skipped,
            "errors": errors[:100],
            "generated_accounts": generated_accounts,
        }
    )


@bp.get("/students/export")
@roles_required("counselor", "psychologist", "admin")
def export_students():
    user = get_current_user()
    students = student_query_for(user).order_by(Student.student_no).all()
    rows = [
        [
            item.student_no,
            item.name,
            item.department,
            item.major,
            item.grade,
            item.class_name,
            item.counselor.full_name if item.counselor else "",
            item.risk_level,
            item.last_assessed_at.isoformat() if item.last_assessed_at else "",
            item.status,
        ]
        for item in students
    ]
    audit("student.export", "student", detail={"count": len(rows)})
    db.session.commit()
    return csv_download(
        "students.csv",
        ["学号", "姓名", "学院", "专业", "年级", "班级", "辅导员", "风险等级", "最近评估时间", "状态"],
        rows,
    )


@bp.get("/students/<int:student_id>/timeline")
@roles_required("counselor", "psychologist", "admin")
def student_timeline(student_id: int):
    user = get_current_user()
    student, error = _find_student_or_404(student_id)
    if error:
        return error
    assessments = RiskAssessment.query.filter_by(student_id=student.id).order_by(RiskAssessment.created_at.desc()).all()
    alerts = RiskAlert.query.filter_by(student_id=student.id).order_by(RiskAlert.created_at.desc()).all()
    followups = FollowUp.query.filter_by(student_id=student.id).order_by(FollowUp.created_at.desc()).all()
    requests = HelpRequest.query.filter_by(student_id=student.id).order_by(HelpRequest.created_at.desc()).all()
    audit("student.view_timeline", "student", student.id)
    db.session.commit()
    return jsonify(
        {
            "student": student_dict(student, user, detail=True),
            "assessments": [assessment_dict(item) for item in assessments],
            "alerts": [alert_dict(item, detail=True) for item in alerts],
            "followups": [followup_dict(item, user) for item in followups],
            "help_requests": [help_request_dict(item, user) for item in requests],
        }
    )


def _questionnaire_available(questionnaire: Questionnaire, student: Student) -> bool:
    now = utcnow()
    start_at = questionnaire.start_at
    end_at = questionnaire.end_at
    if start_at and start_at.tzinfo is None:
        start_at = start_at.replace(tzinfo=timezone.utc)
    if end_at and end_at.tzinfo is None:
        end_at = end_at.replace(tzinfo=timezone.utc)
    if questionnaire.status != "published":
        return False
    if start_at and start_at > now:
        return False
    if end_at and end_at < now:
        return False
    if questionnaire.target_departments and student.department not in questionnaire.target_departments:
        return False
    if questionnaire.target_grades and student.grade not in questionnaire.target_grades:
        return False
    return True


@bp.get("/questionnaires")
@active_user_required
def list_questionnaires():
    user = get_current_user()
    query = Questionnaire.query
    status = request.args.get("status")
    if user.role == "student":
        student = user.student_profile
        if not student:
            return jsonify({"items": []})
        candidates = query.order_by(Questionnaire.created_at.desc()).all()
        items = []
        for item in candidates:
            if not _questionnaire_available(item, student):
                continue
            data = questionnaire_dict(item, user)
            submission = QuestionnaireSubmission.query.filter_by(questionnaire_id=item.id, student_id=student.id).first()
            data["submitted"] = bool(submission)
            data["submitted_at"] = submission.submitted_at.isoformat() if submission else None
            items.append(data)
        return jsonify({"items": items})
    if status:
        query = query.filter(Questionnaire.status == status)
    return paginate(query.order_by(Questionnaire.created_at.desc()), lambda item: questionnaire_dict(item, user))


def _apply_question_payload(questionnaire: Questionnaire, questions: list[dict]):
    if not isinstance(questions, list) or not questions:
        raise ValueError("问卷至少需要一道题")
    questionnaire.questions.clear()
    for index, item in enumerate(questions, start=1):
        text = str(item.get("text", "")).strip()
        if not text:
            raise ValueError(f"第 {index} 道题缺少题目内容")
        question_type = item.get("question_type", "scale")
        if question_type not in {"scale", "single", "multiple", "text"}:
            raise ValueError(f"第 {index} 道题类型无效")
        questionnaire.questions.append(
            Question(
                order_no=int(item.get("order_no") or index),
                text=text,
                question_type=question_type,
                category=str(item.get("category") or "general"),
                required=as_bool(item.get("required"), True),
                options=item.get("options") or [],
                scoring=item.get("scoring") or {},
                critical_values=item.get("critical_values") or [],
            )
        )


@bp.post("/questionnaires")
@roles_required("psychologist", "admin")
def create_questionnaire():
    user = get_current_user()
    data = payload()
    error = require_fields(data, ("title", "questions"))
    if error:
        return error
    item = Questionnaire(
        title=str(data["title"]).strip(),
        description=data.get("description"),
        instructions=data.get("instructions"),
        status="draft",
        start_at=parse_datetime(data.get("start_at")),
        end_at=parse_datetime(data.get("end_at")),
        target_departments=data.get("target_departments") or [],
        target_grades=data.get("target_grades") or [],
        created_by=user.id,
    )
    try:
        _apply_question_payload(item, data["questions"])
    except ValueError as exc:
        return api_error(str(exc), 400, "validation_error")
    db.session.add(item)
    db.session.flush()
    audit("questionnaire.create", "questionnaire", item.id)
    db.session.commit()
    return jsonify(questionnaire_dict(item, user, include_questions=True)), 201


@bp.get("/questionnaires/<int:questionnaire_id>")
@active_user_required
def get_questionnaire(questionnaire_id: int):
    user = get_current_user()
    item = db.session.get(Questionnaire, questionnaire_id)
    if not item:
        return api_error("问卷不存在", 404, "not_found")
    if user.role == "student":
        student = user.student_profile
        if not student or not _questionnaire_available(item, student):
            return api_error("问卷未开放或不在你的填写范围内", 403, "not_available")
    return jsonify(questionnaire_dict(item, user, include_questions=True))


@bp.patch("/questionnaires/<int:questionnaire_id>")
@roles_required("psychologist", "admin")
def update_questionnaire(questionnaire_id: int):
    user = get_current_user()
    item = db.session.get(Questionnaire, questionnaire_id)
    if not item:
        return api_error("问卷不存在", 404, "not_found")
    data = payload()
    for field in ("title", "description", "instructions", "target_departments", "target_grades"):
        if field in data:
            setattr(item, field, data[field])
    if "start_at" in data:
        item.start_at = parse_datetime(data.get("start_at"))
    if "end_at" in data:
        item.end_at = parse_datetime(data.get("end_at"))
    if "questions" in data:
        if item.status != "draft" or item.submissions:
            return api_error("已有答卷或非草稿状态的问卷不能修改题目", 409, "questionnaire_locked")
        try:
            _apply_question_payload(item, data["questions"])
        except ValueError as exc:
            return api_error(str(exc), 400, "validation_error")
    audit("questionnaire.update", "questionnaire", item.id)
    db.session.commit()
    return jsonify(questionnaire_dict(item, user, include_questions=True))


@bp.post("/questionnaires/<int:questionnaire_id>/status")
@roles_required("psychologist", "admin")
def set_questionnaire_status(questionnaire_id: int):
    user = get_current_user()
    item = db.session.get(Questionnaire, questionnaire_id)
    if not item:
        return api_error("问卷不存在", 404, "not_found")
    status = payload().get("status")
    transitions = {
        "draft": {"published"},
        "published": {"closed"},
        "closed": {"published"},
    }
    if status not in transitions.get(item.status, set()):
        return api_error("不允许的问卷状态变更", 409, "invalid_transition")
    if status == "published" and not item.questions:
        return api_error("没有题目的问卷不能发布", 400, "empty_questionnaire")
    old_status = item.status
    item.status = status
    audit("questionnaire.change_status", "questionnaire", item.id, {"from": old_status, "to": status})
    db.session.commit()
    return jsonify(questionnaire_dict(item, user))


@bp.post("/questionnaires/<int:questionnaire_id>/submit")
@roles_required("student")
def submit_questionnaire(questionnaire_id: int):
    user = get_current_user()
    student = user.student_profile
    if not student:
        return api_error("当前账号未绑定学生档案", 400, "missing_student_profile")
    item = db.session.get(Questionnaire, questionnaire_id)
    if not item:
        return api_error("问卷不存在", 404, "not_found")
    if not _questionnaire_available(item, student):
        return api_error("问卷未开放或不在你的填写范围内", 403, "not_available")
    if QuestionnaireSubmission.query.filter_by(questionnaire_id=item.id, student_id=student.id).first():
        return api_error("该问卷已经提交，不能重复填写", 409, "already_submitted")
    data = payload()
    answers = data.get("answers")
    if not isinstance(answers, list):
        return api_error("答案格式无效", 400, "validation_error")
    answer_values = {}
    valid_question_ids = {question.id for question in item.questions}
    for answer in answers:
        try:
            question_id = int(answer.get("question_id"))
        except (TypeError, ValueError):
            return api_error("答案中存在无效题目编号", 400, "validation_error")
        if question_id not in valid_question_ids:
            return api_error("答案包含不属于该问卷的题目", 400, "validation_error")
        answer_values[question_id] = answer.get("value")
    try:
        submission = create_submission(item, student, answer_values)
    except ValueError as exc:
        db.session.rollback()
        return api_error(str(exc), 400, "validation_error")
    audit("questionnaire.submit", "submission", submission.id, {"questionnaire_id": item.id})
    db.session.commit()
    return jsonify(submission_dict(submission, user, include_answers=True)), 201


@bp.get("/questionnaires/<int:questionnaire_id>/submissions")
@roles_required("counselor", "psychologist", "admin")
def list_questionnaire_submissions(questionnaire_id: int):
    user = get_current_user()
    item = db.session.get(Questionnaire, questionnaire_id)
    if not item:
        return api_error("问卷不存在", 404, "not_found")
    query = QuestionnaireSubmission.query.filter_by(questionnaire_id=item.id).join(Student)
    if user.role == "counselor":
        query = query.filter(Student.counselor_id == user.id)
    risk_level = request.args.get("risk_level")
    if risk_level:
        query = query.filter(QuestionnaireSubmission.risk_level == risk_level)
    query = query.order_by(QuestionnaireSubmission.submitted_at.desc())
    return paginate(query, lambda submission: submission_dict(submission, user))


@bp.get("/submissions/mine")
@roles_required("student")
def my_submissions():
    user = get_current_user()
    if not user.student_profile:
        return jsonify({"items": []})
    items = (
        QuestionnaireSubmission.query.filter_by(student_id=user.student_profile.id)
        .order_by(QuestionnaireSubmission.submitted_at.desc())
        .all()
    )
    return jsonify({"items": [submission_dict(item, user) for item in items]})


@bp.get("/submissions/<int:submission_id>")
@active_user_required
def get_submission(submission_id: int):
    user = get_current_user()
    item = db.session.get(QuestionnaireSubmission, submission_id)
    if not item:
        return api_error("答卷不存在", 404, "not_found")
    if not can_access_student(user, item.student):
        return api_error("无权查看该答卷", 403, "forbidden")
    return jsonify(submission_dict(item, user, include_answers=True))


@bp.post("/assessments/manual")
@roles_required("counselor", "psychologist")
def manual_assessment():
    user = get_current_user()
    data = payload()
    error = require_fields(data, ("student_id", "score", "reasons"))
    if error:
        return error
    student = db.session.get(Student, int(data["student_id"]))
    if not student:
        return api_error("学生不存在", 404, "not_found")
    if not can_access_student(user, student):
        return api_error("无权评估该学生", 403, "forbidden")
    reasons = data.get("reasons")
    if isinstance(reasons, str):
        reasons = [reasons]
    if not isinstance(reasons, list) or not any(str(item).strip() for item in reasons):
        return api_error("请填写至少一条人工观察原因", 400, "validation_error")
    try:
        score = int(data["score"])
    except (TypeError, ValueError):
        return api_error("风险分数必须是 0 到 100 的整数", 400, "validation_error")
    assessment, alert = create_manual_assessment(
        student=student,
        score=score,
        reasons=[str(item).strip() for item in reasons if str(item).strip()],
        source_type="manual_observation",
        reviewed_by=user.id,
        factors={"note": data.get("note")},
    )
    audit("assessment.manual_create", "assessment", assessment.id, {"student_id": student.id})
    db.session.commit()
    return jsonify(
        {
            "assessment": assessment_dict(assessment),
            "alert": alert_dict(alert, detail=True) if alert else None,
        }
    ), 201
