from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_

from .extensions import db
from .models import (
    Answer,
    FollowUp,
    HelpRequest,
    Notification,
    Question,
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

RISK_ORDER = {"low": 0, "concern": 1, "high": 2, "urgent": 3}
ACTIVE_ALERT_STATUSES = {"pending", "confirmed", "following", "referred", "observing"}


def parse_datetime(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError("日期时间格式无效，应使用 ISO 8601 格式") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def get_rule(code: str, *, default_weight: int = 0, default_config: dict | None = None) -> tuple[bool, int, dict]:
    rule = RiskRule.query.filter_by(code=code).first()
    if not rule:
        return True, default_weight, default_config or {}
    return rule.enabled, rule.weight, rule.config or {}


def level_from_score(score: int) -> str:
    _, _, config = get_rule(
        "level_thresholds",
        default_config={"concern": 30, "high": 60, "urgent": 80},
    )
    concern = int(config.get("concern", 30))
    high = int(config.get("high", 60))
    urgent = int(config.get("urgent", 80))
    if score >= urgent:
        return "urgent"
    if score >= high:
        return "high"
    if score >= concern:
        return "concern"
    return "low"


def _value_key(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def score_answer(question: Question, value: Any) -> tuple[float, float, bool]:
    scoring = question.scoring or {}
    critical_values = {_value_key(item) for item in (question.critical_values or [])}

    if question.question_type == "multiple":
        values = value if isinstance(value, list) else []
        score = sum(float(scoring.get(_value_key(item), 0)) for item in values)
        max_score = sum(float(v) for v in scoring.values()) if scoring else float(len(question.options or []))
        critical = any(_value_key(item) in critical_values for item in values)
        return score, max_score, critical

    if question.question_type == "text":
        return 0.0, 0.0, False

    key = _value_key(value)
    if key in scoring:
        score = float(scoring[key])
    else:
        try:
            score = float(value)
        except (TypeError, ValueError):
            score = 0.0

    if scoring:
        max_score = max(float(v) for v in scoring.values())
    else:
        numeric_values = []
        for option in question.options or []:
            raw = option.get("value") if isinstance(option, dict) else option
            try:
                numeric_values.append(float(raw))
            except (TypeError, ValueError):
                continue
        max_score = max(numeric_values, default=max(score, 1.0))
    return score, max_score, key in critical_values


def create_submission(
    questionnaire: Questionnaire,
    student: Student,
    answer_values: dict[int, Any],
) -> QuestionnaireSubmission:
    submission = QuestionnaireSubmission(questionnaire=questionnaire, student=student)
    db.session.add(submission)
    db.session.flush()

    total = 0.0
    maximum = 0.0
    for question in questionnaire.questions:
        if question.id not in answer_values:
            if question.required:
                raise ValueError(f"第 {question.order_no} 题为必答题")
            continue
        value = answer_values[question.id]
        score, max_score, critical = score_answer(question, value)
        total += score
        maximum += max_score
        db.session.add(
            Answer(
                submission_id=submission.id,
                question_id=question.id,
                value=value,
                score=score,
                triggered_critical=critical,
            )
        )

    submission.total_score = round(total, 2)
    submission.max_score = round(maximum, 2)
    db.session.flush()
    assessment, _ = assess_questionnaire_submission(submission)
    submission.risk_level = assessment.level
    return submission


def assess_questionnaire_submission(submission: QuestionnaireSubmission) -> tuple[RiskAssessment, RiskAlert | None]:
    enabled, base_weight, _ = get_rule("questionnaire_score", default_weight=70)
    normalized_ratio = (submission.total_score / submission.max_score) if submission.max_score > 0 else 0
    score = round(normalized_ratio * (base_weight if enabled else 0))
    reasons: list[str] = []
    factors: dict[str, Any] = {
        "questionnaire_raw_score": submission.total_score,
        "questionnaire_max_score": submission.max_score,
        "questionnaire_normalized": round(normalized_ratio * 100, 1),
    }

    category_scores: dict[str, float] = {}
    critical_questions: list[int] = []
    for answer in submission.answers:
        category = answer.question.category or "general"
        category_scores[category] = category_scores.get(category, 0) + answer.score
        if answer.triggered_critical:
            critical_questions.append(answer.question.order_no)
    factors["category_scores"] = category_scores

    if normalized_ratio >= 0.7:
        reasons.append("本次问卷综合得分处于较高区间")
    elif normalized_ratio >= 0.4:
        reasons.append("本次问卷存在需要持续关注的状态变化")

    critical_enabled, _, _ = get_rule("critical_answer", default_weight=100)
    if critical_enabled and critical_questions:
        score = max(score, 95)
        reasons.append(f"第 {', '.join(str(x) for x in critical_questions)} 题触发安全相关人工复核条件")
        factors["critical_questions"] = critical_questions

    previous = (
        RiskAssessment.query.filter(
            RiskAssessment.student_id == submission.student_id,
            RiskAssessment.id != getattr(submission.assessment, "id", None),
        )
        .order_by(RiskAssessment.created_at.desc())
        .first()
    )
    trend_enabled, trend_weight, trend_config = get_rule(
        "trend_increase",
        default_weight=10,
        default_config={"minimum_increase": 15},
    )
    if previous and trend_enabled:
        increase = score - previous.score
        factors["previous_score"] = previous.score
        factors["score_change"] = increase
        if increase >= int(trend_config.get("minimum_increase", 15)):
            score += trend_weight
            reasons.append("与上次评估相比风险分数明显上升")

    repeated_enabled, repeated_weight, repeated_config = get_rule(
        "repeated_elevated",
        default_weight=8,
        default_config={"count": 2, "minimum_score": 30},
    )
    if repeated_enabled:
        count = int(repeated_config.get("count", 2))
        minimum = int(repeated_config.get("minimum_score", 30))
        recent = (
            RiskAssessment.query.filter_by(student_id=submission.student_id)
            .order_by(RiskAssessment.created_at.desc())
            .limit(count)
            .all()
        )
        if len(recent) >= count and all(item.score >= minimum for item in recent):
            score += repeated_weight
            reasons.append(f"最近 {count} 次评估持续处于关注区间")
            factors["repeated_elevated"] = True

    score = max(0, min(100, int(round(score))))
    level = level_from_score(score)
    if not reasons:
        reasons.append("本次结果未触发明显风险条件")

    assessment = RiskAssessment(
        student_id=submission.student_id,
        submission_id=submission.id,
        source_type="questionnaire",
        source_id=submission.id,
        score=score,
        level=level,
        reasons=reasons,
        factors=factors,
    )
    db.session.add(assessment)
    db.session.flush()
    alert = sync_assessment(assessment)
    return assessment, alert


def create_manual_assessment(
    student: Student,
    score: int,
    reasons: list[str],
    source_type: str,
    source_id: int | None = None,
    reviewed_by: int | None = None,
    factors: dict | None = None,
) -> tuple[RiskAssessment, RiskAlert | None]:
    bounded = max(0, min(100, int(score)))
    assessment = RiskAssessment(
        student_id=student.id,
        source_type=source_type,
        source_id=source_id,
        score=bounded,
        level=level_from_score(bounded),
        reasons=reasons or ["人工观察记录"],
        factors=factors or {},
        status="reviewed" if reviewed_by else "system_generated",
        reviewed_by=reviewed_by,
        reviewed_at=utcnow() if reviewed_by else None,
    )
    db.session.add(assessment)
    db.session.flush()
    return assessment, sync_assessment(assessment)


def create_help_request_assessment(help_request: HelpRequest) -> tuple[RiskAssessment, RiskAlert | None]:
    _, _, config = get_rule(
        "help_request",
        default_config={"normal": 35, "important": 65, "urgent": 95},
    )
    score = int(config.get(help_request.urgency, 35))
    reasons = ["学生主动提交求助申请"]
    if help_request.urgency == "important":
        reasons.append("学生将求助紧急程度标记为重要")
    elif help_request.urgency == "urgent":
        reasons.append("学生将求助紧急程度标记为紧急，需要尽快人工联系")
    return create_manual_assessment(
        student=help_request.student,
        score=score,
        reasons=reasons,
        source_type="help_request",
        source_id=help_request.id,
        factors={"urgency": help_request.urgency, "consent_to_contact": help_request.consent_to_contact},
    )


def sync_assessment(assessment: RiskAssessment) -> RiskAlert | None:
    student = assessment.student
    student.risk_score = assessment.score
    student.risk_level = assessment.level
    student.last_assessed_at = assessment.created_at or utcnow()

    if assessment.level == "low":
        active_alert = (
            RiskAlert.query.filter(
                RiskAlert.student_id == student.id,
                RiskAlert.status.in_(ACTIVE_ALERT_STATUSES),
            )
            .order_by(RiskAlert.created_at.desc())
            .first()
        )
        if active_alert and RISK_ORDER[active_alert.level] > RISK_ORDER[student.risk_level]:
            student.risk_level = active_alert.level
        return None

    now = utcnow()
    due_delta = {
        "concern": timedelta(days=3),
        "high": timedelta(days=1),
        "urgent": timedelta(hours=2),
    }[assessment.level]
    due_at = now + due_delta
    summary = "；".join(assessment.reasons)

    alert = (
        RiskAlert.query.filter(
            RiskAlert.student_id == student.id,
            RiskAlert.status.in_(ACTIVE_ALERT_STATUSES),
        )
        .order_by(RiskAlert.created_at.desc())
        .first()
    )
    if alert:
        if RISK_ORDER[assessment.level] > RISK_ORDER[alert.level]:
            alert.level = assessment.level
            alert.title = f"{student.name}风险等级上升"
        alert.assessment_id = assessment.id
        if summary not in alert.reason_summary:
            alert.reason_summary = f"{alert.reason_summary}\n{summary}"[:2000]
        if not alert.due_at or due_at < alert.due_at:
            alert.due_at = due_at
        alert.updated_at = now
    else:
        alert = RiskAlert(
            student_id=student.id,
            assessment_id=assessment.id,
            level=assessment.level,
            title=f"{student.name}新增{assessment.level}风险预警",
            reason_summary=summary,
            status="pending",
            assigned_to=student.counselor_id,
            due_at=due_at,
        )
        db.session.add(alert)
        db.session.flush()

    notify_alert(alert)
    return alert


def notify_alert(alert: RiskAlert) -> None:
    recipients: set[int] = set()
    if alert.assigned_to:
        recipients.add(alert.assigned_to)
    for user_id, in User.query.with_entities(User.id).filter(User.role == "psychologist", User.active.is_(True)).all():
        recipients.add(user_id)
    for user_id in recipients:
        existing = Notification.query.filter_by(
            user_id=user_id,
            related_type="alert",
            related_id=alert.id,
        ).first()
        if existing:
            existing.title = alert.title
            existing.content = alert.reason_summary[:500]
            existing.type = alert.level
        else:
            db.session.add(
                Notification(
                    user_id=user_id,
                    title=alert.title,
                    content=alert.reason_summary[:500],
                    type=alert.level,
                    related_type="alert",
                    related_id=alert.id,
                )
            )


def refresh_student_risk(student: Student) -> None:
    latest = (
        RiskAssessment.query.filter_by(student_id=student.id)
        .order_by(RiskAssessment.created_at.desc())
        .first()
    )
    active = (
        RiskAlert.query.filter(
            RiskAlert.student_id == student.id,
            RiskAlert.status.in_(ACTIVE_ALERT_STATUSES),
        )
        .order_by(RiskAlert.created_at.desc())
        .first()
    )
    if active:
        student.risk_level = active.level
        student.risk_score = active.assessment.score if active.assessment else (latest.score if latest else 0)
    elif latest:
        student.risk_level = latest.level
        student.risk_score = latest.score
    else:
        student.risk_level = "low"
        student.risk_score = 0


def seed_database(include_demo: bool = True) -> dict[str, int]:
    """Create base configuration and optionally create demonstrative business data.

    With include_demo=False only an initial administrator, risk rules and public
    support resources are created. This keeps a production installation clean.
    """
    created_users = 0
    created_students = 0

    def ensure_user(username: str, full_name: str, role: str, password: str) -> User:
        nonlocal created_users
        user = User.query.filter_by(username=username).first()
        if not user:
            user = User(username=username, full_name=full_name, role=role, must_change_password=True)
            user.set_password(password)
            db.session.add(user)
            db.session.flush()
            created_users += 1
        return user

    admin = ensure_user(
        os.getenv("INITIAL_ADMIN_USERNAME", "admin"),
        os.getenv("INITIAL_ADMIN_NAME", "系统管理员"),
        "admin",
        os.getenv("INITIAL_ADMIN_PASSWORD", "Admin123!"),
    )

    rules = [
        ("questionnaire_score", "问卷基础得分", "将问卷原始得分归一化后计入综合风险分", True, 70, {}),
        ("critical_answer", "安全相关关键题", "触发后直接进入紧急人工复核", True, 100, {}),
        ("trend_increase", "风险上升趋势", "相较上次评估明显上升时加分", True, 10, {"minimum_increase": 15}),
        ("repeated_elevated", "连续异常", "连续多次处于关注区间时加分", True, 8, {"count": 2, "minimum_score": 30}),
        ("help_request", "主动求助", "根据学生标记的紧急程度形成辅助评估", True, 0, {"normal": 35, "important": 65, "urgent": 95}),
        ("level_thresholds", "风险等级阈值", "综合分对应风险等级", True, 0, {"concern": 30, "high": 60, "urgent": 80}),
    ]
    for index, (code, name, description, enabled, weight, config) in enumerate(rules, start=1):
        if not RiskRule.query.filter_by(code=code).first():
            db.session.add(
                RiskRule(
                    code=code,
                    name=name,
                    description=description,
                    enabled=enabled,
                    weight=weight,
                    config=config,
                    priority=index * 10,
                )
            )

    if not ResourceArticle.query.first():
        db.session.add_all(
            [
                ResourceArticle(
                    title="遇到紧急安全风险时怎么办",
                    category="crisis",
                    content="立即离开危险环境，不要独处；联系可信任的家人、同学或老师；前往学校心理中心、校医院或当地急诊。系统预警不能替代现场帮助。",
                    contact_info="请由学校管理员补充本校心理中心和值班联系方式。",
                    created_by=admin.id,
                ),
                ResourceArticle(
                    title="压力过大时的简单处理步骤",
                    category="self_help",
                    content="先暂停高负荷任务，保证基本睡眠和进食；把问题拆成较小步骤；联系可信任的人说明当前困难；连续多日无法缓解时主动预约专业支持。",
                    created_by=admin.id,
                ),
            ]
        )

    questionnaire = None
    students: dict[str, Student] = {}
    user_map: dict[str, User] = {"admin": admin}

    if include_demo:
        demo_users = [
            ("psych", "心理教师", "psychologist", "Psych123!"),
            ("counselor", "示例辅导员", "counselor", "Counselor123!"),
            ("student", "张同学", "student", "Student123!"),
        ]
        for username, full_name, role, password in demo_users:
            user_map[username] = ensure_user(username, full_name, role, password)

        student_specs = [
            ("20230001", "张同学", "student", "计算机学院", "软件工程", "2023", "软工2301"),
            ("20230002", "李同学", None, "计算机学院", "计算机科学与技术", "2023", "计科2301"),
            ("20230003", "王同学", None, "管理学院", "工商管理", "2023", "工商2301"),
            ("20220004", "赵同学", None, "计算机学院", "软件工程", "2022", "软工2201"),
            ("20240005", "陈同学", None, "外国语学院", "英语", "2024", "英语2401"),
        ]
        for no, name, username, department, major, grade, class_name in student_specs:
            student = Student.query.filter_by(student_no=no).first()
            if not student:
                student = Student(
                    student_no=no,
                    name=name,
                    department=department,
                    major=major,
                    grade=grade,
                    class_name=class_name,
                    counselor_id=user_map["counselor"].id,
                    user_id=user_map[username].id if username else None,
                )
                db.session.add(student)
                db.session.flush()
                created_students += 1
            students[no] = student

        questionnaire = Questionnaire.query.filter_by(title="学生近期状态自评（示例）").first()
        if not questionnaire:
            questionnaire = Questionnaire(
                title="学生近期状态自评（示例）",
                description="用于了解最近两周的睡眠、情绪、压力和社会支持变化，仅作辅助筛查，不构成医学诊断。",
                instructions="请根据最近两周的真实情况作答。遇到紧急安全问题时，请立即联系可信任的人、学校心理中心或当地紧急服务，不要只等待系统消息。",
                status="published",
                created_by=user_map["psych"].id,
            )
            db.session.add(questionnaire)
            db.session.flush()
            option4 = [
                {"value": 0, "label": "没有"},
                {"value": 1, "label": "偶尔"},
                {"value": 2, "label": "经常"},
                {"value": 3, "label": "几乎每天"},
            ]
            question_specs = [
                (1, "最近是否难以入睡、容易醒来或睡眠质量明显下降？", "sleep", []),
                (2, "最近是否经常感到情绪低落、无助或难以振作？", "mood", []),
                (3, "最近是否对原本感兴趣的学习或活动明显失去兴趣？", "interest", []),
                (4, "最近是否因学业、人际或家庭问题感到难以承受的压力？", "stress", []),
                (5, "最近是否明显回避同学、朋友或集体活动？", "social", []),
                (6, "最近是否经常难以集中注意力，影响日常学习？", "study", []),
                (7, "最近是否觉得缺少可以信任和求助的人？", "support", []),
                (8, "最近是否出现强烈的自我伤害想法，或感到难以保证自身安全？", "safety", [2, 3]),
            ]
            for order_no, text, category, critical in question_specs:
                db.session.add(
                    Question(
                        questionnaire_id=questionnaire.id,
                        order_no=order_no,
                        text=text,
                        question_type="scale",
                        category=category,
                        options=option4,
                        scoring={"0": 0, "1": 1, "2": 2, "3": 3},
                        critical_values=critical,
                    )
                )

    db.session.commit()

    if include_demo and questionnaire and not QuestionnaireSubmission.query.filter_by(
        questionnaire_id=questionnaire.id,
        student_id=students["20230002"].id,
    ).first():
        values_by_order = {1: 2, 2: 2, 3: 2, 4: 3, 5: 1, 6: 2, 7: 2, 8: 0}
        answer_values = {question.id: values_by_order[question.order_no] for question in questionnaire.questions}
        submission = create_submission(questionnaire, students["20230002"], answer_values)
        db.session.flush()
        alert = submission.assessment and RiskAlert.query.filter_by(assessment_id=submission.assessment.id).first()
        if alert:
            alert.status = "observing"
            alert.due_at = utcnow() + timedelta(days=3)
            db.session.add(
                FollowUp(
                    alert_id=alert.id,
                    student_id=students["20230002"].id,
                    counselor_id=user_map["counselor"].id,
                    contact_method="面谈",
                    summary="已进行首次沟通，学生近期学业压力较大，能够正常交流并同意继续跟进。",
                    observed_status="需要关注",
                    action="持续观察",
                    next_followup_at=alert.due_at,
                    confidential=True,
                )
            )
        db.session.commit()

    return {
        "created_users": created_users,
        "created_students": created_students,
        "questionnaires": Questionnaire.query.count(),
        "rules": RiskRule.query.count(),
        "demo": include_demo,
    }
