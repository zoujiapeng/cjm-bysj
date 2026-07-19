from datetime import timedelta

import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.models import Questionnaire, ResourceArticle, RiskAlert, RiskRule, Student, User, utcnow
from app.services import seed_database


@pytest.fixture()
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        seed_database(include_demo=True)
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def login(client, username, password):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    token = response.get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_role_scoped_student_list(client):
    student_headers = login(client, "student", "Student123!")
    response = client.get("/api/students", headers=student_headers)
    assert response.status_code == 200
    body = response.get_json()
    assert body["pagination"]["total"] == 1
    assert body["items"][0]["student_no"] == "20230001"
    assert "risk_score" not in body["items"][0]

    forbidden = client.get("/api/alerts", headers=student_headers)
    assert forbidden.status_code == 403


def test_questionnaire_to_alert_to_followup_workflow(app, client):
    student_headers = login(client, "student", "Student123!")
    questionnaire_list = client.get("/api/questionnaires", headers=student_headers).get_json()["items"]
    questionnaire_id = questionnaire_list[0]["id"]
    questionnaire = client.get(f"/api/questionnaires/{questionnaire_id}", headers=student_headers).get_json()
    answers = [
        {"question_id": question["id"], "value": 3 if question["order_no"] in {2, 4, 8} else 2}
        for question in questionnaire["questions"]
    ]
    submitted = client.post(
        f"/api/questionnaires/{questionnaire_id}/submit",
        headers=student_headers,
        json={"answers": answers},
    )
    assert submitted.status_code == 201
    assert "risk_level" not in submitted.get_json()
    assert "support_message" in submitted.get_json()

    counselor_headers = login(client, "counselor", "Counselor123!")
    alerts = client.get("/api/alerts", headers=counselor_headers).get_json()["items"]
    alert = next(item for item in alerts if item["student_no"] == "20230001")
    assert alert["level"] == "urgent"
    assert "触发" in alert["reason_summary"]

    confirm = client.patch(
        f"/api/alerts/{alert['id']}",
        headers=counselor_headers,
        json={"status": "confirmed"},
    )
    assert confirm.status_code == 200

    followup = client.post(
        "/api/followups",
        headers=counselor_headers,
        json={
            "alert_id": alert["id"],
            "contact_method": "面谈",
            "summary": "已联系学生并完成初步沟通，安排心理教师进一步复核。",
            "observed_status": "需要重点关注",
            "action": "转介心理中心",
            "next_followup_at": (utcnow() + timedelta(days=1)).isoformat(),
            "confidential": True,
        },
    )
    assert followup.status_code == 201
    assert followup.get_json()["action"] == "转介心理中心"

    admin_headers = login(client, "admin", "Admin123!")
    detail = client.get(f"/api/alerts/{alert['id']}", headers=admin_headers)
    assert detail.status_code == 200
    assert detail.get_json()["followups"][0]["redacted"] is True


def test_help_request_creates_explainable_alert(client):
    student_headers = login(client, "student", "Student123!")
    response = client.post(
        "/api/help-requests",
        headers=student_headers,
        json={
            "subject": "希望尽快联系老师",
            "content": "近期压力很大，希望获得支持。",
            "urgency": "important",
            "preferred_contact": "phone",
            "consent_to_contact": True,
        },
    )
    assert response.status_code == 201
    assert response.get_json()["alert_created"] is True
    assert "安全" in response.get_json()["safety_notice"]

    psych_headers = login(client, "psych", "Psych123!")
    alerts = client.get("/api/alerts", headers=psych_headers).get_json()["items"]
    alert = next(item for item in alerts if item["student_no"] == "20230001")
    assert "主动提交求助" in alert["reason_summary"]


def test_risk_threshold_validation(client):
    psych_headers = login(client, "psych", "Psych123!")
    rules = client.get("/api/risk-rules", headers=psych_headers).get_json()["items"]
    threshold = next(item for item in rules if item["code"] == "level_thresholds")
    response = client.patch(
        f"/api/risk-rules/{threshold['id']}",
        headers=psych_headers,
        json={"config": {"concern": 70, "high": 50, "urgent": 80}},
    )
    assert response.status_code == 400


def test_production_seed_does_not_create_demo_business_data():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        result = seed_database(include_demo=False)

        assert result["demo"] is False
        assert User.query.count() == 1
        assert User.query.one().role == "admin"
        assert Student.query.count() == 0
        assert Questionnaire.query.count() == 0
        assert RiskAlert.query.count() == 0
        assert RiskRule.query.count() >= 6
        assert ResourceArticle.query.count() >= 2

        # Initialization is idempotent and must not duplicate the initial account.
        seed_database(include_demo=False)
        assert User.query.count() == 1
        assert Student.query.count() == 0

        db.session.remove()
        db.drop_all()
