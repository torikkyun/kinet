import json
import urllib.request
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, Mock
from uuid import uuid7

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from src.core.config import settings
from src.core.db import SessionLocal
from src.core.errors import AppError, ErrorCode
from src.core.security import decrypt_secret, generate_token, hash_token
from src.core.time import utcnow
from src.main import app
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser, UserSession
from src.modules.instance import email as instance_email
from src.modules.instance.models import SmtpSettings
from src.modules.instance.service import send_email, smtp_is_configured
from src.modules.outbox.models import Outbox
from tests.mailpit import MAILPIT_HOST

_ADMIN = {
    "email": "instance-admin@example.com",
    "name": "Instance admin",
    "password": "correct horse battery",
    "locale": "en",
}
_SMTP = {
    "host": MAILPIT_HOST,
    "port": 1025,
    "username": None,
    "from_address": "kinet@example.com",
    "from_name": "Kinet",
    "use_tls": False,
}


def _setup_godmode(client):
    response = client.post("/api/v1/setup", json=_ADMIN)
    assert response.status_code == 201


def _regular_client() -> TestClient:
    token = generate_token()
    now = utcnow()
    with SessionLocal() as session:
        user = AppUser(
            email="regular@example.com",
            name="Regular",
            password_hash="unused",
            status="active",
        )
        session.add(user)
        session.flush()
        session.add(
            UserSession(
                user_id=user.id,
                token_hash=hash_token(token),
                created_at=now,
                last_used_at=now,
                expires_at=now + timedelta(days=1),
            )
        )
        session.commit()
    regular = TestClient(
        app,
        headers={"Origin": "http://localhost:3101"},
        base_url="https://testserver",
    )
    regular.cookies.set("kinet_session", token)
    return regular


def test_all_instance_routes_are_hidden_from_non_godmode(client):
    _setup_godmode(client)
    regular = _regular_client()
    denied = client.post(f"/api/v1/instance/failed-emails/{uuid7()}/retry")
    assert denied.status_code == 404
    expected = denied.json()["error"]
    expected.pop("request_id")

    calls = [
        lambda: regular.get("/api/v1/instance/settings"),
        lambda: regular.patch("/api/v1/instance/settings", json={"timezone": "UTC"}),
        lambda: regular.get("/api/v1/instance/smtp"),
        lambda: regular.put(
            "/api/v1/instance/smtp", json={**_SMTP, "password": "secret"}
        ),
        lambda: regular.post("/api/v1/instance/smtp/test", json={"to": "a@b.com"}),
        lambda: regular.get("/api/v1/instance/failed-emails"),
        lambda: regular.post(f"/api/v1/instance/failed-emails/{uuid7()}/retry"),
        lambda: regular.get("/api/v1/instance/email-templates"),
        lambda: regular.put(
            "/api/v1/instance/email-templates/invite/en",
            json={"subject": "Hello", "body": "Hello"},
        ),
        lambda: regular.post(
            "/api/v1/instance/email-templates/invite/en/preview", json={}
        ),
    ]
    for call in calls:
        response = call()
        error = response.json()["error"]
        error.pop("request_id")
        assert response.status_code == 404
        assert error == expected
    regular.close()


def test_settings_timezone_smtp_password_and_audit(client, caplog):
    _setup_godmode(client)
    assert client.get("/api/v1/instance/smtp").json() is None
    unconfigured_test = client.post("/api/v1/instance/smtp/test", json={})
    assert unconfigured_test.status_code == 409
    assert unconfigured_test.json()["error"]["code"] == "SMTP_NOT_CONFIGURED"

    settings_response = client.get("/api/v1/instance/settings")
    assert settings_response.status_code == 200
    original_timezone = settings_response.json()["timezone"]
    assert original_timezone == settings.default_timezone

    try:
        changed = client.patch(
            "/api/v1/instance/settings", json={"timezone": "America/Los_Angeles"}
        )
        assert changed.status_code == 200
        assert changed.json()["timezone"] == "America/Los_Angeles"
        invalid_zone = client.patch(
            "/api/v1/instance/settings", json={"timezone": "Not/A_Timezone"}
        )
        assert invalid_zone.status_code == 422
        with SessionLocal() as session:
            settings_audit = session.scalars(
                select(AuditLog).where(AuditLog.resource_type == "instance_settings")
            ).all()
        assert len(settings_audit) == 1
        assert settings_audit[0].changes["timezone"]["after"] == "America/Los_Angeles"
    finally:
        restored = client.patch(
            "/api/v1/instance/settings", json={"timezone": original_timezone}
        )
        assert restored.status_code == 200

    secret = "smtp-provider-secret-never-return"
    saved = client.put("/api/v1/instance/smtp", json={**_SMTP, "password": secret})
    assert saved.status_code == 200
    assert saved.json()["has_password"] is True
    assert "password" not in saved.json()
    assert secret not in saved.text

    fetched = client.get("/api/v1/instance/smtp")
    assert fetched.status_code == 200
    assert fetched.json()["has_password"] is True
    assert secret not in fetched.text
    with SessionLocal() as session:
        smtp = session.get(SmtpSettings, 1)
        assert smtp is not None
        assert smtp.password_enc != secret
        assert decrypt_secret(smtp.password_enc) == secret

    retained = client.put(
        "/api/v1/instance/smtp",
        json={**_SMTP, "host": "retained.example", "password": secret},
    )
    assert retained.status_code == 200
    assert retained.json()["has_password"] is True
    blank_retained = client.put(
        "/api/v1/instance/smtp",
        json={**_SMTP, "host": "retained.example", "password": ""},
    )
    assert blank_retained.status_code == 200
    assert blank_retained.json()["has_password"] is True
    rotated = client.put(
        "/api/v1/instance/smtp",
        json={**_SMTP, "host": "retained.example", "password": "rotated-secret"},
    )
    assert rotated.status_code == 200
    assert rotated.json()["has_password"] is True

    with SessionLocal() as session:
        rows = session.scalars(
            select(AuditLog).where(AuditLog.resource_type == "smtp_settings")
        ).all()
        serialized = json.dumps([row.changes for row in rows])
        # create, host change, password rotation; the blank-password PUT writes nothing.
        assert len(rows) == 3
        assert any(not row.changes for row in rows)
    assert secret not in serialized
    assert "rotated-secret" not in serialized
    assert secret not in caplog.text

    cleared = client.put("/api/v1/instance/smtp", json={**_SMTP, "password": None})
    assert cleared.status_code == 200
    assert cleared.json()["has_password"] is False


def test_moving_smtp_or_dropping_tls_requires_the_password_again(client):
    _setup_godmode(client)
    stored = "stored-smtp-secret"
    client.put(
        "/api/v1/instance/smtp", json={**_SMTP, "use_tls": True, "password": stored}
    )
    with SessionLocal() as session:
        audits_before = session.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.resource_type == "smtp_settings")
        )

    moves = [
        {**_SMTP, "use_tls": True, "host": "other.example"},
        {**_SMTP, "use_tls": True, "port": 2525},
        {**_SMTP, "use_tls": False},
    ]
    for body in moves:
        response = client.put("/api/v1/instance/smtp", json=body)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "VALIDATION_FAILED"
        assert response.json()["error"]["params"] == {
            "errors": [{"loc": ["body", "password"], "type": "password_required"}]
        }
    blank = client.put(
        "/api/v1/instance/smtp",
        json={**_SMTP, "use_tls": True, "host": "other.example", "password": ""},
    )
    assert blank.status_code == 422

    cleared = client.put(
        "/api/v1/instance/smtp",
        json={**_SMTP, "use_tls": True, "host": "other.example", "password": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["has_password"] is False

    with SessionLocal() as session:
        audits_after = session.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.resource_type == "smtp_settings")
        )
    assert audits_after == audits_before + 1


def test_setting_and_clearing_the_smtp_password_is_audited_without_the_secret(client):
    _setup_godmode(client)
    client.put("/api/v1/instance/smtp", json=_SMTP)
    secret = "audited-smtp-secret"

    client.put("/api/v1/instance/smtp", json={**_SMTP, "password": secret})

    with SessionLocal() as session:
        rows = session.scalars(
            select(AuditLog)
            .where(AuditLog.resource_type == "smtp_settings")
            .order_by(AuditLog.occurred_at)
        ).all()
    assert rows[-1].changes == {"has_password": {"before": False, "after": True}}
    assert secret not in json.dumps([row.changes for row in rows])


def test_smtp_test_sends_to_mailpit_and_reports_connection_failure(
    client, clean_mailpit, caplog
):
    _setup_godmode(client)
    saved = client.put("/api/v1/instance/smtp", json=_SMTP)
    assert saved.status_code == 200

    recipient = "smtp-test-recipient@example.com"
    sent = client.post("/api/v1/instance/smtp/test", json={"to": recipient})
    assert sent.status_code == 204
    with SessionLocal() as session:
        send_email(
            session,
            "invite",
            "en",
            "template-recipient@example.com",
            {
                "inviter_name": "<Admin>",
                "workspace_name": "Example",
                "activation_url": "https://example.com/activate#token=sample",
                "expires_at": "later",
            },
        )
    with urllib.request.urlopen(
        f"http://{MAILPIT_HOST}:8025/api/v1/messages", timeout=5
    ) as response:
        messages = json.load(response)["messages"]
    assert any(recipient in json.dumps(message) for message in messages)
    assert any(
        "template-recipient@example.com" in json.dumps(message) for message in messages
    )

    unavailable = client.put(
        "/api/v1/instance/smtp",
        json={
            **_SMTP,
            "host": "missing-smtp.invalid",
            "password": "smtp-failure-secret",
        },
    )
    assert unavailable.status_code == 200
    failed = client.post("/api/v1/instance/smtp/test", json={"to": recipient})
    assert failed.status_code == 502
    assert failed.json()["error"]["code"] == "SMTP_SEND_FAILED"
    assert failed.json()["error"]["params"]["message"]
    assert "smtp-failure-secret" not in failed.text
    assert "smtp-failure-secret" not in caplog.text


def test_smtp_client_uses_ten_second_timeout(monkeypatch):
    smtp_client = MagicMock()
    smtp_client.__enter__.return_value = smtp_client
    smtp_client.send_message.return_value = None
    smtp_factory = Mock(return_value=smtp_client)
    monkeypatch.setattr(instance_email.smtplib, "SMTP", smtp_factory)
    settings = SmtpSettings(
        host="smtp.example.com",
        port=25,
        from_address="sender@example.com",
        from_name="Sender",
        use_tls=False,
    )

    instance_email.send_smtp(settings, "recipient@example.com", "Subject", "Body")

    smtp_factory.assert_called_once_with("smtp.example.com", 25, timeout=10)


def test_failed_email_list_resolves_recipient_and_retry_resets_job(client):
    _setup_godmode(client)
    secret = "outbox-password-secret"
    assert (
        client.put(
            "/api/v1/instance/smtp", json={**_SMTP, "password": secret}
        ).status_code
        == 200
    )
    now = datetime.now(UTC)
    with SessionLocal() as session:
        user = AppUser(email="invitee@example.com", name="Invitee", status="invited")
        session.add(user)
        session.flush()
        user_job = Outbox(
            kind="invite",
            payload={"user_id": str(user.id), "token": "never-return-this"},
            status="failed",
            attempts=3,
            next_attempt_at=now,
            last_error=f"SMTP unavailable: {secret}",
        )
        email_job = Outbox(
            kind="password_reset",
            payload={"email": "reset@example.com"},
            status="pending",
            attempts=1,
            next_attempt_at=now,
        )
        empty_job = Outbox(
            kind="unknown",
            payload={},
            status="failed",
            attempts=10,
            next_attempt_at=now,
        )
        done_job = Outbox(
            kind="invite",
            payload={"email": "done@example.com"},
            status="done",
            attempts=1,
            next_attempt_at=now,
        )
        session.add_all([user_job, email_job, empty_job, done_job])
        session.commit()
        user_job_id = user_job.id
        email_job_id = email_job.id
        empty_job_id = empty_job.id
        done_job_id = done_job.id

    listed = client.get("/api/v1/instance/failed-emails")
    assert listed.status_code == 200
    by_id = {item["id"]: item for item in listed.json()["items"]}
    assert by_id[str(user_job_id)]["to_email"] == "invitee@example.com"
    assert by_id[str(email_job_id)]["to_email"] == "reset@example.com"
    assert by_id[str(empty_job_id)]["to_email"] is None
    assert str(done_job_id) not in by_id
    assert "never-return-this" not in listed.text
    assert secret not in listed.text

    retried = client.post(f"/api/v1/instance/failed-emails/{user_job_id}/retry")
    assert retried.status_code == 202
    assert retried.json()["status"] == "pending"
    assert retried.json()["attempts"] == 0
    assert retried.json()["to_email"] == "invitee@example.com"
    with SessionLocal() as session:
        job = session.get(Outbox, user_job_id)
        assert job is not None
        assert job.next_attempt_at <= utcnow()
        assert job.last_error is None

    done_retry = client.post(f"/api/v1/instance/failed-emails/{done_job_id}/retry")
    assert done_retry.status_code == 409
    missing_retry = client.post(f"/api/v1/instance/failed-emails/{uuid7()}/retry")
    assert missing_retry.status_code == 404


def test_template_routes_validate_escape_and_restore_edits(client):
    _setup_godmode(client)
    templates = client.get("/api/v1/instance/email-templates")
    assert templates.status_code == 200
    assert len(templates.json()["items"]) == 4
    original = next(
        item
        for item in templates.json()["items"]
        if item["key"] == "invite" and item["locale"] == "en"
    )
    path = "/api/v1/instance/email-templates/invite/en"

    try:
        updated = client.put(
            path,
            json={
                "subject": "Hello {{workspace_name}}",
                "body": "<p>{{inviter_name}}</p>",
            },
        )
        assert updated.status_code == 200
        assert updated.json()["subject"] == "Hello {{workspace_name}}"
        with SessionLocal() as session:
            audit_rows = session.scalars(
                select(AuditLog).where(AuditLog.resource_type == "email_template")
            ).all()
            assert audit_rows

        preview = client.post(
            path + "/preview",
            json={
                "subject": "Hello {{inviter_name}}",
                "body": "<p>{{inviter_name}}</p>",
            },
        )
        assert preview.status_code == 200
        assert "A &amp; B" in preview.json()["body"]
        assert "A & B" in preview.json()["subject"]

        unknown = client.post(
            path + "/preview",
            json={"subject": "Hello {{unknown}}", "body": "{{inviter_name}}"},
        )
        assert unknown.status_code == 422
        assert unknown.json()["error"]["code"] == "TEMPLATE_VARIABLE_UNKNOWN"
        unknown_saved = client.put(
            path,
            json={"subject": "Hello", "body": "{{unknown}}"},
        )
        assert unknown_saved.status_code == 422
        assert unknown_saved.json()["error"]["code"] == "TEMPLATE_VARIABLE_UNKNOWN"

        injected_subject = client.put(
            path,
            json={
                "subject": "Hello\r\nBcc: attacker@example.com",
                "body": "Safe",
            },
        )
        assert injected_subject.status_code == 422
        injected_from_name = client.put(
            "/api/v1/instance/smtp",
            json={**_SMTP, "from_name": "Kinet\r\nBcc: attacker@example.com"},
        )
        assert injected_from_name.status_code == 422
    finally:
        restored = client.put(
            path,
            json={"subject": original["subject"], "body": original["body"]},
        )
        assert restored.status_code == 200


def test_instance_email_send_requires_configured_smtp(client, db_session):
    assert not smtp_is_configured(db_session)
    try:
        send_email(
            db_session,
            "invite",
            "en",
            "recipient@example.com",
            {
                "inviter_name": "Admin",
                "workspace_name": "Workspace",
                "activation_url": "https://example.com/activate",
                "expires_at": "later",
            },
        )
    except AppError as exc:
        assert exc.code == ErrorCode.SMTP_NOT_CONFIGURED
    else:
        raise AssertionError("unconfigured SMTP must not send email")
