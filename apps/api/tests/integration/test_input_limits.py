import uuid
from datetime import timedelta

from sqlalchemy import func, select

from src.core.db import SessionLocal
from src.core.security import hash_token
from src.core.time import utcnow
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser, UserSession

_TEN_THOUSAND = "x" * 10_000
_OVER_TEN_THOUSAND = "x" * 10_001
_OVER_FIFTY_THOUSAND = "x" * 50_001
_WORKSPACE = "/api/v1/workspaces/limits"


def _godmode_session(client, db_session) -> None:
    user = AppUser(
        email=f"{uuid.uuid4().hex}@example.com",
        name="Limits",
        status="active",
        is_godmode=True,
    )
    db_session.add(user)
    db_session.flush()
    token = uuid.uuid4().hex
    now = utcnow()
    db_session.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            created_at=now,
            last_used_at=now,
            expires_at=now + timedelta(days=1),
            ip="127.0.0.1",
        )
    )
    db_session.commit()
    client.cookies.set("kinet_session", token)


def _audit_count() -> int:
    with SessionLocal() as session:
        return session.scalar(select(func.count()).select_from(AuditLog))


def _workspace(client, db_session) -> None:
    _godmode_session(client, db_session)
    created = client.post(
        "/api/v1/workspaces", json={"name": "Limits", "slug": "limits"}
    )
    assert created.status_code == 201


def test_project_description_is_capped_on_create_and_update(client, db_session):
    _workspace(client, db_session)
    audits = _audit_count()

    too_long = client.post(
        f"{_WORKSPACE}/projects",
        json={"key": "LIM", "name": "Limit", "description": _OVER_TEN_THOUSAND},
    )
    assert too_long.status_code == 422
    assert _audit_count() == audits

    created = client.post(
        f"{_WORKSPACE}/projects",
        json={"key": "LIM", "name": "Limit", "description": _TEN_THOUSAND},
    )
    assert created.status_code == 201
    audits = _audit_count()

    patched = client.patch(
        f"{_WORKSPACE}/projects/LIM", json={"description": _OVER_TEN_THOUSAND}
    )
    assert patched.status_code == 422
    assert _audit_count() == audits


def test_role_description_is_capped_on_create_and_update(client, db_session):
    _workspace(client, db_session)
    audits = _audit_count()

    too_long = client.post(
        f"{_WORKSPACE}/roles",
        json={"name": "Reviewer", "description": _OVER_TEN_THOUSAND},
    )
    assert too_long.status_code == 422
    assert _audit_count() == audits

    created = client.post(
        f"{_WORKSPACE}/roles",
        json={"name": "Reviewer", "description": _TEN_THOUSAND},
    )
    assert created.status_code == 201
    audits = _audit_count()

    patched = client.patch(
        f"{_WORKSPACE}/roles/{created.json()['id']}",
        json={"description": _OVER_TEN_THOUSAND},
    )
    assert patched.status_code == 422
    assert _audit_count() == audits


def test_member_invite_limits_overrides_and_rejects_control_characters_in_name(
    client, db_session
):
    _workspace(client, db_session)
    audits = _audit_count()
    grant = {"project_key": "LIM", "role_id": str(uuid.uuid4())}

    too_many = client.post(
        f"{_WORKSPACE}/members",
        json={"email": "many@example.com", "overrides": [grant] * 201},
    )
    assert too_many.status_code == 422

    bad_name = client.post(
        f"{_WORKSPACE}/members",
        json={"email": "bad-name@example.com", "name": "Bad\nName"},
    )
    assert bad_name.status_code == 422
    assert _audit_count() == audits


def test_email_template_bodies_are_capped(client, db_session):
    _godmode_session(client, db_session)
    template = "/api/v1/instance/email-templates/invite/vi"

    too_long = client.put(template, json={"subject": "S", "body": _OVER_FIFTY_THOUSAND})
    assert too_long.status_code == 422
    preview = client.post(f"{template}/preview", json={"body": _OVER_FIFTY_THOUSAND})
    assert preview.status_code == 422


def test_smtp_username_and_password_are_capped(client, db_session):
    _godmode_session(client, db_session)
    base = {
        "host": "smtp.example.com",
        "port": 587,
        "from_address": "kinet@example.com",
        "from_name": "Kinet",
        "use_tls": True,
    }

    long_username = client.put(
        "/api/v1/instance/smtp", json={**base, "username": "u" * 321}
    )
    assert long_username.status_code == 422
    long_password = client.put(
        "/api/v1/instance/smtp", json={**base, "password": "p" * 1001}
    )
    assert long_password.status_code == 422
    assert client.get("/api/v1/instance/smtp").json() is None
