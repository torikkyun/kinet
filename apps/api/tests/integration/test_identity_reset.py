import logging
import threading
import time
import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from src.core.db import SessionLocal
from src.core.security import generate_token, hash_password, hash_token, verify_password
from src.core.time import utcnow
from src.main import app
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser, PasswordResetToken, UserSession
from src.modules.outbox import service as outbox
from src.modules.outbox.models import Outbox

PASSWORD = "correct horse battery"
NEW_PASSWORD = "another correct horse"
_ORIGIN = {"Origin": "http://localhost:3101"}


def _create_user(
    email: str, password: str | None = PASSWORD, *, status: str = "active"
) -> uuid.UUID:
    with SessionLocal() as session:
        now = utcnow()
        user = AppUser(
            email=email,
            name="Person",
            password_hash=hash_password(password) if password is not None else None,
            status=status,
            locale="vi",
            created_at=now,
            updated_at=now,
        )
        session.add(user)
        session.commit()
        return user.id


def _add_session(user_id: uuid.UUID) -> None:
    with SessionLocal() as session:
        now = utcnow()
        session.add(
            UserSession(
                user_id=user_id,
                token_hash=hash_token(generate_token()),
                created_at=now,
                last_used_at=now,
                expires_at=now + timedelta(days=30),
                ip="testclient",
            )
        )
        session.commit()


def _add_reset(
    user_id: uuid.UUID,
    token: str,
    *,
    expires_in: timedelta = timedelta(hours=1),
    used: bool = False,
) -> uuid.UUID:
    with SessionLocal() as session:
        now = utcnow()
        row = PasswordResetToken(
            user_id=user_id,
            token_hash=hash_token(token),
            created_at=now,
            expires_at=now + expires_in,
            used_at=now if used else None,
        )
        session.add(row)
        session.commit()
        return row.id


def _reset(client, token: str, password: str = NEW_PASSWORD):
    return client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "password": password},
    )


def _rows(model):
    with SessionLocal() as session:
        return list(session.scalars(select(model)).all())


def test_forgot_password_answers_204_for_unknown_invited_disabled_and_active(client):
    _create_user("active@example.com")
    _create_user("invited@example.com", password=None, status="invited")
    _create_user("disabled@example.com", status="disabled")

    for email in (
        "missing@example.com",
        "invited@example.com",
        "disabled@example.com",
        "active@example.com",
    ):
        response = client.post("/api/v1/auth/forgot-password", json={"email": email})
        assert response.status_code == 204
        assert response.content == b""

    rows = _rows(PasswordResetToken)
    assert len(rows) == 1
    assert rows[0].user_id  # only the active user got a row


def test_forgot_password_queues_one_job_with_only_the_reset_id(client):
    user_id = _create_user("active@example.com")

    client.post("/api/v1/auth/forgot-password", json={"email": "ACTIVE@example.com"})

    rows = _rows(PasswordResetToken)
    assert len(rows) == 1
    reset = rows[0]
    assert reset.user_id == user_id
    assert reset.token_hash is None
    assert reset.expires_at is None
    assert reset.used_at is None

    jobs = _rows(Outbox)
    assert len(jobs) == 1
    assert jobs[0].kind == "password_reset"
    assert jobs[0].payload == {"reset_id": str(reset.id)}
    assert _rows(AuditLog) == []


def test_forgot_password_allows_one_request_per_five_minutes(client):
    _create_user("active@example.com")
    body = {"email": "active@example.com"}

    client.post("/api/v1/auth/forgot-password", json=body)
    client.post("/api/v1/auth/forgot-password", json=body)
    assert len(_rows(PasswordResetToken)) == 1
    assert len(_rows(Outbox)) == 1

    with SessionLocal() as session:
        session.execute(
            update(PasswordResetToken).values(
                created_at=utcnow() - timedelta(minutes=6)
            )
        )
        session.commit()

    client.post("/api/v1/auth/forgot-password", json=body)
    assert len(_rows(PasswordResetToken)) == 2


def test_reset_consumes_the_token_once_and_revokes_every_session(client):
    user_id = _create_user("user@example.com")
    _add_session(user_id)
    token = generate_token()
    reset_id = _add_reset(user_id, token)

    response = _reset(client, token)

    assert response.status_code == 204
    assert response.content == b""

    with SessionLocal() as session:
        user = session.get(AppUser, user_id)
        assert verify_password(NEW_PASSWORD, user.password_hash)
        assert not verify_password(PASSWORD, user.password_hash)
        assert session.get(PasswordResetToken, reset_id).used_at is not None

    assert _rows(UserSession) == []
    rows = _rows(AuditLog)
    assert [row.action for row in rows] == ["password_reset"]
    assert rows[0].resource_id == str(user_id)

    again = _reset(client, token)
    assert again.status_code == 400
    assert again.json()["error"]["code"] == "TOKEN_INVALID"


def test_an_expired_reset_token_is_rejected(client):
    user_id = _create_user("user@example.com")
    token = generate_token()
    _add_reset(user_id, token, expires_in=timedelta(minutes=-1))

    response = _reset(client, token)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "TOKEN_INVALID"


def test_a_used_reset_token_is_rejected(client):
    user_id = _create_user("user@example.com")
    token = generate_token()
    _add_reset(user_id, token, used=True)

    response = _reset(client, token)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "TOKEN_INVALID"


def test_an_unknown_reset_token_is_rejected(client):
    response = _reset(client, generate_token())

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "TOKEN_INVALID"


def test_resetting_with_one_token_closes_the_others(client):
    user_id = _create_user("user@example.com")
    first = generate_token()
    second = generate_token()
    _add_reset(user_id, first)
    _add_reset(user_id, second)

    assert _reset(client, first).status_code == 204

    assert all(row.used_at is not None for row in _rows(PasswordResetToken))
    assert _reset(client, second).status_code == 400


def test_reset_is_rejected_for_a_disabled_user(client):
    user_id = _create_user("user@example.com", status="disabled")
    token = generate_token()
    _add_reset(user_id, token)

    response = _reset(client, token)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "TOKEN_INVALID"


def test_no_password_or_token_leaks_into_response_audit_or_logs(client, caplog):
    user_id = _create_user("user@example.com")
    token = generate_token()
    _add_reset(user_id, token)

    with caplog.at_level(logging.DEBUG):
        response = _reset(client, token)

    assert response.status_code == 204
    assert token not in response.text
    assert NEW_PASSWORD not in response.text
    assert token not in caplog.text
    assert NEW_PASSWORD not in caplog.text

    rows = _rows(AuditLog)
    assert len(rows) == 1
    assert rows[0].changes == {}
    assert token not in str(rows[0].changes)
    assert NEW_PASSWORD not in str(rows[0].changes)


def _reset_concurrently(tokens: tuple[str, str]) -> list[int]:
    barrier = threading.Barrier(2)
    statuses: list[int] = []

    def attempt(token: str) -> None:
        with TestClient(app, headers=_ORIGIN) as c:
            barrier.wait()
            statuses.append(_reset(c, token).status_code)

    threads = [threading.Thread(target=attempt, args=(token,)) for token in tokens]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return statuses


def test_two_resets_for_one_user_do_not_deadlock(client):
    # Two live reset links for one user are realistic: one request per five
    # minutes and links live an hour. Lock order must not invert against the
    # godmode paths that lock the user first.
    for attempt in range(10):
        user_id = _create_user(f"user{attempt}@example.com")
        first = generate_token()
        second = generate_token()
        _add_reset(user_id, first)
        _add_reset(user_id, second)

        statuses = _reset_concurrently((first, second))

        assert sorted(statuses) == [204, 400], f"iteration {attempt}: {statuses}"


def test_one_reset_token_cannot_be_used_by_two_requests(client):
    user_id = _create_user("same-token@example.com")
    token = generate_token()
    _add_reset(user_id, token)

    statuses = _reset_concurrently((token, token))

    assert sorted(statuses) == [204, 400]
    assert len([row for row in _rows(AuditLog) if row.action == "password_reset"]) == 1


def test_concurrent_forgot_requests_queue_one_email(client, monkeypatch):
    _create_user("active@example.com")
    real_enqueue = outbox.enqueue

    def slow_enqueue(session, kind, payload=None):
        # Widen the window between the recent-request check and the commit so
        # four requests genuinely overlap; the user row lock must still let
        # only the first through.
        time.sleep(0.1)
        return real_enqueue(session, kind, payload)

    monkeypatch.setattr(outbox, "enqueue", slow_enqueue)
    barrier = threading.Barrier(4)

    def request_reset() -> None:
        with TestClient(app, headers=_ORIGIN) as c:
            barrier.wait()
            c.post(
                "/api/v1/auth/forgot-password",
                json={"email": "active@example.com"},
            )

    threads = [threading.Thread(target=request_reset) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(_rows(PasswordResetToken)) == 1
    assert len(_rows(Outbox)) == 1
