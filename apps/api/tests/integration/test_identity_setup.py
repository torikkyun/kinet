import threading

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from src.core.config import settings
from src.core.db import SessionLocal
from src.main import app
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser, UserSession
from src.modules.identity.rules import SESSION_TTL

_ADMIN = {
    "email": " Admin@Example.COM ",
    "name": "Admin",
    "password": "correct horse battery",
    "locale": "vi",
}


def _count_users() -> int:
    with SessionLocal() as session:
        return session.scalar(select(func.count()).select_from(AppUser))


def test_setup_status_is_open_on_a_fresh_instance(client):
    response = client.get("/api/v1/setup")

    assert response.status_code == 200
    assert response.json() == {"closed": False, "requires_token": False}


def test_setup_creates_the_first_godmode_with_a_session_and_one_audit_row(client):
    response = client.post("/api/v1/setup", json=_ADMIN)

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "admin@example.com"
    assert body["is_godmode"] is True
    assert body["status"] == "active"
    assert "password" not in response.text
    assert set(body) == {
        "id",
        "email",
        "name",
        "locale",
        "is_godmode",
        "kind",
        "status",
    }

    cookie = response.headers["set-cookie"]
    assert "kinet_session=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Path=/" in cookie
    assert "Secure" in cookie  # COOKIE_SECURE defaults to true

    with SessionLocal() as session:
        user = session.scalars(select(AppUser)).one()
        assert user.is_godmode is True
        assert user.status == "active"
        assert user.password_hash and user.password_hash.startswith("scrypt$")

        user_session = session.scalars(select(UserSession)).one()
        assert user_session.user_id == user.id
        assert user_session.expires_at - user_session.created_at == SESSION_TTL
        assert user_session.last_used_at == user_session.created_at
        assert user_session.ip

        audits = session.scalars(select(AuditLog)).all()
        assert len(audits) == 1
        row = audits[0]
        assert (row.resource_type, row.action) == ("user", "register")
        assert row.resource_id == str(user.id)
        assert row.actor_type == "user"
        assert row.actor_id == user.id
        assert row.changes["is_godmode"] == {"before": None, "after": True}
        assert "password_hash" not in row.changes


def test_setup_closes_after_the_first_user(client):
    assert client.post("/api/v1/setup", json=_ADMIN).status_code == 201

    status = client.get("/api/v1/setup")
    assert status.json() == {"closed": True, "requires_token": False}

    second = client.post("/api/v1/setup", json=_ADMIN)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "SETUP_CLOSED"


def test_setup_requires_the_configured_token(client, monkeypatch):
    monkeypatch.setattr(settings, "setup_token", "s3cret-token")

    assert client.get("/api/v1/setup").json() == {
        "closed": False,
        "requires_token": True,
    }

    missing = client.post("/api/v1/setup", json=_ADMIN)
    assert missing.status_code == 403
    assert missing.json()["error"]["code"] == "SETUP_TOKEN_INVALID"

    wrong = client.post("/api/v1/setup", json={**_ADMIN, "token": "wrong"})
    assert wrong.status_code == 403
    assert wrong.json()["error"]["code"] == "SETUP_TOKEN_INVALID"

    right = client.post("/api/v1/setup", json={**_ADMIN, "token": "s3cret-token"})
    assert right.status_code == 201


def test_a_non_ascii_setup_token_is_rejected_as_invalid(client, monkeypatch):
    monkeypatch.setattr(settings, "setup_token", "s3cret-token")

    response = client.post("/api/v1/setup", json={**_ADMIN, "token": "sécret"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "SETUP_TOKEN_INVALID"


def test_a_non_ascii_configured_token_can_authorize_setup(client, monkeypatch):
    monkeypatch.setattr(settings, "setup_token", "bí-mật")

    wrong = client.post("/api/v1/setup", json={**_ADMIN, "token": "bí-mật!"})
    assert wrong.status_code == 403
    assert wrong.json()["error"]["code"] == "SETUP_TOKEN_INVALID"

    right = client.post("/api/v1/setup", json={**_ADMIN, "token": "bí-mật"})
    assert right.status_code == 201


def test_the_session_cookie_follows_cookie_secure(client, monkeypatch):
    monkeypatch.setattr(settings, "cookie_secure", False)

    response = client.post("/api/v1/setup", json=_ADMIN)

    assert response.status_code == 201
    assert "Secure" not in response.headers["set-cookie"]


def test_two_concurrent_setups_create_exactly_one_godmode():
    statuses: list[int] = []
    barrier = threading.Barrier(2)

    def attempt() -> None:
        with TestClient(app, headers={"Origin": "http://localhost:3101"}) as client:
            barrier.wait()
            statuses.append(client.post("/api/v1/setup", json=_ADMIN).status_code)

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(statuses) == [201, 409]
    assert _count_users() == 1
