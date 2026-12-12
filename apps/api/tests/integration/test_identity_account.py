import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from src.core.db import SessionLocal
from src.core.security import generate_token, hash_password, hash_token, verify_password
from src.core.time import utcnow
from src.main import app
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser, PasswordResetToken, UserSession
from src.modules.workspaces.models import Invitation, Workspace, WorkspaceMembership

PASSWORD = "correct horse battery"
NEW_PASSWORD = "another correct horse"
_ORIGIN = {"Origin": "http://localhost:3101"}


def _make_user(
    email: str,
    password: str | None = PASSWORD,
    *,
    status: str = "active",
    is_godmode: bool = False,
) -> uuid.UUID:
    with SessionLocal() as session:
        now = utcnow()
        user = AppUser(
            email=email,
            name="Person",
            password_hash=hash_password(password) if password is not None else None,
            status=status,
            is_godmode=is_godmode,
            locale="vi",
            created_at=now,
            updated_at=now,
        )
        session.add(user)
        session.commit()
        return user.id


def _sign_in(email: str, password: str = PASSWORD) -> TestClient:
    client = TestClient(app, headers=_ORIGIN, base_url="https://testserver")
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200
    return client


def _setup_admin(client) -> dict:
    response = client.post(
        "/api/v1/setup",
        json={"email": "admin@example.com", "name": "Admin", "password": PASSWORD},
    )
    assert response.status_code == 201
    return response.json()


def _audits() -> list[AuditLog]:
    with SessionLocal() as session:
        return list(session.scalars(select(AuditLog)).all())


def test_me_returns_the_session_user(client):
    user_id = _make_user("user@example.com")
    signed_in = _sign_in("user@example.com")

    response = signed_in.get("/api/v1/me")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(user_id)
    assert body["email"] == "user@example.com"
    assert body["is_godmode"] is False
    assert "password" not in response.text


def test_update_profile_records_one_audit_row_per_real_change(client):
    _make_user("user@example.com")
    signed_in = _sign_in("user@example.com")

    response = signed_in.patch("/api/v1/me", json={"name": "New Name", "locale": "en"})

    assert response.status_code == 200
    assert (response.json()["name"], response.json()["locale"]) == ("New Name", "en")
    updates = [row for row in _audits() if row.action == "update"]
    assert len(updates) == 1
    assert updates[0].resource_type == "user"
    assert updates[0].changes == {
        "locale": {"before": "vi", "after": "en"},
        "name": {"before": "Person", "after": "New Name"},
    }

    unchanged = signed_in.patch("/api/v1/me", json={})
    assert unchanged.status_code == 200
    assert len([row for row in _audits() if row.action == "update"]) == 1


def test_change_password_keeps_the_current_session_and_revokes_others(client):
    user_id = _make_user("user@example.com")
    current = _sign_in("user@example.com")
    other = _sign_in("user@example.com")

    response = current.post(
        "/api/v1/me/password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )

    assert response.status_code == 204
    assert current.get("/api/v1/me").status_code == 200
    assert other.get("/api/v1/me").status_code == 401

    with SessionLocal() as session:
        user = session.get(AppUser, user_id)
        assert verify_password(NEW_PASSWORD, user.password_hash)
        assert not verify_password(PASSWORD, user.password_hash)
        assert len(session.scalars(select(UserSession)).all()) == 1

    assert [row.action for row in _audits()].count("password_change") == 1

    rejected = current.post(
        "/api/v1/me/password",
        json={"current_password": "wrong password", "new_password": NEW_PASSWORD},
    )
    assert rejected.status_code == 401
    assert rejected.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_logout_deletes_only_the_current_session(client):
    _make_user("user@example.com")
    current = _sign_in("user@example.com")
    other = _sign_in("user@example.com")

    response = current.post("/api/v1/auth/logout")

    assert response.status_code == 204
    assert current.get("/api/v1/me").status_code == 401
    assert other.get("/api/v1/me").status_code == 200
    assert [row.action for row in _audits()].count("logout") == 1

    cleared = response.headers["set-cookie"]
    assert "kinet_session=" in cleared
    assert "Max-Age=0" in cleared
    assert "Path=/" in cleared


def test_disable_takes_effect_on_the_next_request(client):
    _setup_admin(client)
    victim_id = _make_user("victim@example.com")
    victim = _sign_in("victim@example.com")
    assert victim.get("/api/v1/me").status_code == 200

    response = client.patch(f"/api/v1/users/{victim_id}", json={"disabled": True})

    assert response.status_code == 200
    assert response.json()["status"] == "disabled"
    assert victim.get("/api/v1/me").status_code == 401
    assert [row.action for row in _audits()][-1] == "user_disable"

    enabled = client.patch(f"/api/v1/users/{victim_id}", json={"disabled": False})
    assert enabled.status_code == 200
    assert enabled.json()["status"] == "active"
    assert victim.get("/api/v1/me").status_code == 401

    fresh = _sign_in("victim@example.com")
    assert fresh.get("/api/v1/me").status_code == 200


def test_enable_without_a_password_returns_to_invited(client):
    _setup_admin(client)
    invited_id = _make_user("invited@example.com", password=None, status="invited")

    disabled = client.patch(f"/api/v1/users/{invited_id}", json={"disabled": True})
    assert disabled.status_code == 200
    assert disabled.json()["status"] == "disabled"

    enabled = client.patch(f"/api/v1/users/{invited_id}", json={"disabled": False})
    assert enabled.status_code == 200
    assert enabled.json()["status"] == "invited"


def test_disable_cancels_pending_invitation_and_reset_tokens(client):
    admin = _setup_admin(client)
    victim_id = _make_user("victim@example.com")

    with SessionLocal() as session:
        workspace = Workspace(name="ACME", slug="acme")
        session.add(workspace)
        session.flush()
        session.add(
            WorkspaceMembership(
                user_id=victim_id, workspace_id=workspace.id, role_id=None
            )
        )
        session.flush()
        invitation = Invitation(
            user_id=victim_id,
            workspace_id=workspace.id,
            invited_by_id=uuid.UUID(admin["id"]),
            token_hash=hash_token(generate_token()),
            locale="vi",
            expires_at=utcnow() + timedelta(days=7),
            created_at=utcnow(),
        )
        reset = PasswordResetToken(
            user_id=victim_id,
            token_hash=hash_token(generate_token()),
            created_at=utcnow(),
            expires_at=utcnow() + timedelta(hours=1),
        )
        session.add_all([invitation, reset])
        session.commit()
        invitation_id, reset_id = invitation.id, reset.id

    assert (
        client.patch(f"/api/v1/users/{victim_id}", json={"disabled": True}).status_code
        == 200
    )

    with SessionLocal() as session:
        assert session.get(PasswordResetToken, reset_id).used_at is not None
        invitation_row = session.scalars(select(Invitation)).one()
        assert invitation_row.id == invitation_id
        assert invitation_row.used_at is not None
