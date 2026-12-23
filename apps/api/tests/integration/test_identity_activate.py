import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.core.db import SessionLocal
from src.core.security import generate_token, hash_password, hash_token, verify_password
from src.core.time import utcnow
from src.main import app
from src.modules.audit.models import AuditLog
from src.modules.identity import service as identity_service
from src.modules.identity.models import AppUser, UserSession
from src.modules.instance.models import SmtpSettings
from src.modules.workspaces.models import (
    Invitation,
    Workspace,
    WorkspaceMembership,
)
from tests.invitations import backdate_invitation
from tests.mailpit import MAILPIT_HOST

PASSWORD = "correct horse battery"
NEW_PASSWORD = "another correct horse"
_ORIGIN = {"Origin": "http://localhost:3101"}


def _create_admin(client) -> uuid.UUID:
    with SessionLocal() as session:
        admin = AppUser(
            email="admin@example.com",
            name="Admin",
            password_hash=hash_password(PASSWORD),
            is_godmode=True,
            status="active",
        )
        raw_token = generate_token()
        session.add(admin)
        session.flush()
        session.add(
            UserSession(
                user_id=admin.id,
                token_hash=hash_token(raw_token),
                expires_at=utcnow() + timedelta(days=1),
            )
        )
        session.commit()
        admin_id = admin.id
    client.cookies.set("kinet_session", raw_token)
    return admin_id


def _add_invitation(
    admin_id: uuid.UUID,
    *,
    email: str,
    slug: str,
    token: str,
    user_id: uuid.UUID | None = None,
) -> tuple[uuid.UUID, uuid.UUID]:
    with SessionLocal() as session:
        user = session.get(AppUser, user_id) if user_id else None
        if user is None:
            user = AppUser(email=email, name="Pending", status="invited")
            session.add(user)
            session.flush()
        workspace = Workspace(name=slug.title(), slug=slug)
        session.add(workspace)
        session.flush()
        session.add(WorkspaceMembership(user_id=user.id, workspace_id=workspace.id))
        session.flush()
        session.add(
            Invitation(
                user_id=user.id,
                workspace_id=workspace.id,
                invited_by_id=admin_id,
                token_hash=hash_token(token),
                expires_at=utcnow() + timedelta(days=7),
            )
        )
        session.commit()
        return user.id, workspace.id


def _activate(client, token: str):
    return client.post(
        "/api/v1/auth/activate",
        json={"token": token, "password": NEW_PASSWORD, "name": "Activated"},
    )


def _token_invalid_body(response) -> dict:
    body = response.json()
    body["error"].pop("request_id", None)
    return body


def test_activation_creates_session_updates_user_and_audits(client):
    admin_id = _create_admin(client)
    token = generate_token()
    user_id, _ = _add_invitation(
        admin_id, email="pending@example.com", slug="activate", token=token
    )
    second_token = generate_token()
    _add_invitation(
        admin_id,
        email="pending@example.com",
        slug="second",
        token=second_token,
        user_id=user_id,
    )

    response = _activate(client, token)

    assert response.status_code == 200
    assert response.json() == {
        "id": str(user_id),
        "email": "pending@example.com",
        "name": "Activated",
        "locale": "vi",
        "is_godmode": False,
        "kind": "human",
        "status": "active",
    }
    session_cookie = response.headers["set-cookie"]
    assert "kinet_session=" in session_cookie and "httponly" in session_cookie.lower()
    assert client.get("/api/v1/me").json()["id"] == str(user_id)

    with SessionLocal() as session:
        user = session.get(AppUser, user_id)
        invitations = session.scalars(
            select(Invitation).where(Invitation.user_id == user_id)
        ).all()
        assert user.status == "active"
        assert verify_password(NEW_PASSWORD, user.password_hash)
        assert invitations and all(
            invitation.used_at is not None for invitation in invitations
        )
        activation_audits = session.scalars(
            select(AuditLog).where(
                AuditLog.action == "activate", AuditLog.resource_id == str(user_id)
            )
        ).all()
        assert len(activation_audits) == 1
        assert activation_audits[0].actor_id == user_id


def test_invalid_activation_reasons_have_identical_error_body(client):
    admin_id = _create_admin(client)
    expected = _token_invalid_body(_activate(client, generate_token()))

    wrong = generate_token()
    _add_invitation(
        admin_id, email="wrong@example.com", slug="wrong", token=generate_token()
    )
    wrong_response = _activate(client, wrong)

    expired = generate_token()
    expired_id, _ = _add_invitation(
        admin_id, email="expired@example.com", slug="expired", token=expired
    )
    with SessionLocal() as session:
        invitation = session.scalars(
            select(Invitation).where(Invitation.user_id == expired_id)
        ).one()
        invitation.expires_at = utcnow() - timedelta(seconds=1)
        session.commit()
    expired_response = _activate(client, expired)

    used = generate_token()
    used_id, _ = _add_invitation(
        admin_id, email="used@example.com", slug="used", token=used
    )
    with SessionLocal() as session:
        invitation = session.scalars(
            select(Invitation).where(Invitation.user_id == used_id)
        ).one()
        invitation.used_at = utcnow()
        session.commit()
    used_response = _activate(client, used)

    active = generate_token()
    active_id, _ = _add_invitation(
        admin_id, email="active@example.com", slug="active", token=active
    )
    with SessionLocal() as session:
        user = session.get(AppUser, active_id)
        user.status = "active"
        session.commit()
    active_response = _activate(client, active)

    for response in (wrong_response, expired_response, used_response, active_response):
        assert response.status_code == 400
        assert _token_invalid_body(response) == expected


@pytest.mark.parametrize(
    "change",
    ("disable", "disable_enable", "email", "membership", "resend"),
)
def test_invalidated_invitation_links_have_identical_error_body(client, change):
    admin_id = _create_admin(client)
    token = generate_token()
    user_id, workspace_id = _add_invitation(
        admin_id,
        email=f"{change}@example.com",
        slug="activation",
        token=token,
    )
    if change == "disable":
        response = client.patch(f"/api/v1/users/{user_id}", json={"disabled": True})
        assert response.status_code == 200
    elif change == "disable_enable":
        disabled = client.patch(f"/api/v1/users/{user_id}", json={"disabled": True})
        enabled = client.patch(f"/api/v1/users/{user_id}", json={"disabled": False})
        assert disabled.status_code == enabled.status_code == 200
    elif change == "email":
        response = client.patch(
            f"/api/v1/users/{user_id}", json={"email": "changed@example.com"}
        )
        assert response.status_code == 200
    elif change == "membership":
        response = client.delete(f"/api/v1/workspaces/activation/members/{user_id}")
        assert response.status_code == 204
    else:
        with SessionLocal() as session:
            session.add(
                SmtpSettings(
                    id=1,
                    host=MAILPIT_HOST,
                    port=1025,
                    from_address="sender@example.com",
                    from_name="Sender",
                    use_tls=False,
                )
            )
            session.commit()
        backdate_invitation(user_id, workspace_id, seconds=61)
        response = client.post(
            f"/api/v1/workspaces/activation/members/{user_id}/resend-invite"
        )
        assert response.status_code == 202

    invalid = _activate(client, token)
    assert invalid.status_code == 400
    expected = _token_invalid_body(_activate(client, generate_token()))
    assert _token_invalid_body(invalid) == expected


def test_invites_in_two_workspaces_work_until_one_activates(client):
    admin_id = _create_admin(client)
    first_token, second_token = generate_token(), generate_token()
    user_id, _ = _add_invitation(
        admin_id, email="multi@example.com", slug="first", token=first_token
    )
    _add_invitation(
        admin_id,
        email="multi@example.com",
        slug="second",
        token=second_token,
        user_id=user_id,
    )

    first = _activate(client, first_token)
    second = _activate(client, second_token)

    assert first.status_code == 200
    assert first.json()["id"] == str(user_id)
    assert second.status_code == 400
    assert second.json()["error"]["code"] == "TOKEN_INVALID"


def _activate_concurrently(token: str) -> list[int]:
    barrier = threading.Barrier(2)

    def attempt() -> int:
        with TestClient(app, headers=_ORIGIN, base_url="https://testserver") as client:
            barrier.wait(timeout=10)
            return _activate(client, token).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(lambda _: attempt(), range(2)))


def test_one_activation_token_cannot_be_used_by_two_requests():
    with TestClient(app, headers=_ORIGIN, base_url="https://testserver") as client:
        admin_id = _create_admin(client)
    for attempt in range(20):
        token = generate_token()
        user_id, _ = _add_invitation(
            admin_id,
            email=f"concurrent-{attempt}@example.com",
            slug=f"activation-{attempt}",
            token=token,
        )

        statuses = _activate_concurrently(token)

        assert sorted(statuses) == [200, 400], f"attempt {attempt}: {statuses}"
        with SessionLocal() as session:
            user = session.get(AppUser, user_id)
            audits = session.scalars(
                select(AuditLog).where(
                    AuditLog.action == "activate",
                    AuditLog.resource_id == str(user_id),
                )
            ).all()
            assert user.status == "active"
            assert len(audits) == 1


def test_activation_racing_disable_never_leaves_an_active_session(client, monkeypatch):
    admin_id = _create_admin(client)
    admin_token = client.cookies.get("kinet_session")
    original_lock_user = identity_service._lock_user

    for attempt in range(20):
        token = generate_token()
        user_id, _ = _add_invitation(
            admin_id,
            email=f"activation-disable-{attempt}@example.com",
            slug=f"activation-disable-{attempt}",
            token=token,
        )
        user_locked = threading.Event()
        resume_activation = threading.Event()
        disable_started = threading.Event()
        disable_done = threading.Event()
        statuses = {}
        first_lock = True
        lock_guard = threading.Lock()

        def pause_after_user_lock(session, locked_user_id):
            nonlocal first_lock
            user = original_lock_user(session, locked_user_id)
            with lock_guard:
                pause = locked_user_id == user_id and first_lock
                if pause:
                    first_lock = False
            if pause:
                user_locked.set()
                assert resume_activation.wait(timeout=10)
            return user

        def activate():
            with TestClient(
                app, headers=_ORIGIN, base_url="https://testserver"
            ) as activation_client:
                statuses["activate"] = _activate(activation_client, token).status_code

        def disable():
            with TestClient(
                app, headers=_ORIGIN, base_url="https://testserver"
            ) as disable_client:
                disable_client.cookies.set("kinet_session", admin_token)
                disable_started.set()
                response = disable_client.patch(
                    f"/api/v1/users/{user_id}", json={"disabled": True}
                )
                statuses["disable"] = response.status_code
                disable_done.set()

        monkeypatch.setattr(identity_service, "_lock_user", pause_after_user_lock)
        activation_thread = threading.Thread(target=activate)
        disable_thread = threading.Thread(target=disable)
        activation_thread.start()
        assert user_locked.wait(timeout=10)
        disable_thread.start()
        assert disable_started.wait(timeout=10)
        disable_finished_before_activation = disable_done.wait(timeout=0.1)
        resume_activation.set()
        activation_thread.join(timeout=10)
        disable_thread.join(timeout=10)

        assert not activation_thread.is_alive()
        assert not disable_thread.is_alive()
        assert not disable_finished_before_activation
        assert statuses == {"activate": 200, "disable": 200}
        with SessionLocal() as session:
            user = session.get(AppUser, user_id)
            live_session = session.scalar(
                select(UserSession.id).where(
                    UserSession.user_id == user_id,
                    UserSession.expires_at > utcnow(),
                )
            )
            assert not (user.status == "active" and live_session is not None)
