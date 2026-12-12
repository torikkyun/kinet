"""R1: revoking a session must win while an old-session request is running.

The session row is touched after the handler, so a request whose session is
older than five minutes holds no session-row lock while it runs. Disable, reset
and a password change from another session lock the user first and then delete
sessions; with the touch back at the gate (before `yield`) the two orders
deadlock and the revocation returns 500 without taking effect.
"""

import uuid
from datetime import timedelta
from threading import Event, Thread

from sqlalchemy import select

from src.core.db import SessionLocal
from src.core.security import generate_token, hash_password, hash_token, verify_password
from src.core.time import utcnow
from src.modules.identity import service
from src.modules.identity.models import AppUser, PasswordResetToken, UserSession

PASSWORD = "correct horse battery"
NEW_PASSWORD = "another correct horse"


def _create_user(
    email: str,
    *,
    password: str | None = PASSWORD,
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


def _add_session(user_id: uuid.UUID, *, age: timedelta = timedelta(0)) -> str:
    token = generate_token()
    with SessionLocal() as session:
        now = utcnow()
        session.add(
            UserSession(
                user_id=user_id,
                token_hash=hash_token(token),
                created_at=now,
                last_used_at=now - age,
                expires_at=now + timedelta(days=30),
                ip="testclient",
            )
        )
        session.commit()
    return token


def _add_reset(user_id: uuid.UUID) -> str:
    token = generate_token()
    with SessionLocal() as session:
        now = utcnow()
        session.add(
            PasswordResetToken(
                user_id=user_id,
                token_hash=hash_token(token),
                created_at=now,
                expires_at=now + timedelta(hours=1),
            )
        )
        session.commit()
    return token


def _cookie(token: str) -> dict[str, str]:
    return {"Cookie": f"kinet_session={token}"}


def _race(client, monkeypatch, old_token: str, act) -> tuple[object, object, bool]:
    """Run `act` while PATCH /me is paused right after the authentication gate.

    Returns (patch_me_response, act_response, act_finished). `act_finished` is
    False when the interleaved action was still blocked after five seconds,
    which is exactly the R1 failure.
    """
    started = Event()
    release = Event()
    real_update = service.update_profile

    def paused_update(session, user_id, payload):
        started.set()
        release.wait(timeout=10)
        return real_update(session, user_id, payload)

    monkeypatch.setattr(service, "update_profile", paused_update)

    patch_box: dict = {}
    act_box: dict = {}

    def send_patch():
        patch_box["response"] = client.patch(
            "/api/v1/me", json={"name": "Updated"}, headers=_cookie(old_token)
        )

    def send_act():
        act_box["response"] = act()

    patcher = Thread(target=send_patch)
    actor = Thread(target=send_act)
    patcher.start()
    try:
        assert started.wait(timeout=5), "PATCH /me never reached the handler"
        actor.start()
        actor.join(timeout=5)
        act_finished = not actor.is_alive()
    finally:
        release.set()
        patcher.join(timeout=10)
        if actor.ident is not None:
            actor.join(timeout=10)
    return patch_box["response"], act_box.get("response"), act_finished


def _sessions_of(user_id: uuid.UUID) -> list[UserSession]:
    with SessionLocal() as session:
        return list(
            session.scalars(
                select(UserSession).where(UserSession.user_id == user_id)
            ).all()
        )


def test_a_disable_wins_while_an_old_session_request_is_running(client, monkeypatch):
    user_id = _create_user("race-disable@example.com")
    old_token = _add_session(user_id, age=timedelta(minutes=6))
    god_id = _create_user("race-disable-god@example.com", is_godmode=True)
    god_token = _add_session(god_id)

    def disable():
        return client.patch(
            f"/api/v1/users/{user_id}",
            json={"disabled": True},
            headers=_cookie(god_token),
        )

    patch_response, disable_response, finished = _race(
        client, monkeypatch, old_token, disable
    )

    assert finished, "disable waited on the running request"
    assert disable_response.status_code == 200
    assert patch_response.status_code == 200
    with SessionLocal() as session:
        assert session.get(AppUser, user_id).status == "disabled"
    assert _sessions_of(user_id) == []


def test_a_reset_wins_while_an_old_session_request_is_running(client, monkeypatch):
    user_id = _create_user("race-reset@example.com")
    old_token = _add_session(user_id, age=timedelta(minutes=6))
    reset_token = _add_reset(user_id)

    def reset():
        return client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "password": NEW_PASSWORD},
        )

    patch_response, reset_response, finished = _race(
        client, monkeypatch, old_token, reset
    )

    assert finished, "reset waited on the running request"
    assert reset_response.status_code == 204
    assert patch_response.status_code == 200
    assert _sessions_of(user_id) == []
    with SessionLocal() as session:
        user = session.get(AppUser, user_id)
        assert verify_password(NEW_PASSWORD, user.password_hash)


def test_a_password_change_wins_while_an_old_session_request_is_running(
    client, monkeypatch
):
    user_id = _create_user("race-change@example.com")
    old_token = _add_session(user_id, age=timedelta(minutes=6))
    other_token = _add_session(user_id)

    def change():
        return client.post(
            "/api/v1/me/password",
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
            headers=_cookie(other_token),
        )

    patch_response, change_response, finished = _race(
        client, monkeypatch, old_token, change
    )

    assert finished, "the password change waited on the running request"
    assert change_response.status_code == 204
    assert patch_response.status_code == 200
    assert [row.token_hash for row in _sessions_of(user_id)] == [
        hash_token(other_token)
    ]
    with SessionLocal() as session:
        user = session.get(AppUser, user_id)
        assert verify_password(NEW_PASSWORD, user.password_hash)
