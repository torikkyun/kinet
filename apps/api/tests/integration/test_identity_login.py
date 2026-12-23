import hashlib
import threading
import time
import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from src.core.db import SessionLocal
from src.core.security import hash_password
from src.core.security import verify_password as check_password
from src.core.time import utcnow
from src.main import app
from src.modules.audit.models import AuditLog
from src.modules.identity import service
from src.modules.identity.models import AppUser, LoginThrottle, UserSession
from src.modules.identity.rules import SESSION_TTL
from src.modules.identity.schemas import LoginRequest

PASSWORD = "correct horse battery"
WRONG_PASSWORD = "not the password"
_ORIGIN = {"Origin": "http://localhost:3101"}


def _create_user(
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


def _login(client, email: str, password: str = WRONG_PASSWORD):
    return client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )


def _audits() -> list[AuditLog]:
    with SessionLocal() as session:
        return list(session.scalars(select(AuditLog)).all())


def _throttle(email: str) -> LoginThrottle:
    with SessionLocal() as session:
        return session.scalars(
            select(LoginThrottle).where(LoginThrottle.email == email)
        ).one()


def test_login_sets_a_30_day_session_and_records_one_login(client):
    user_id = _create_user("user@example.com")

    response = _login(client, "USER@example.com", PASSWORD)

    assert response.status_code == 200
    assert response.json()["id"] == str(user_id)
    assert "password" not in response.text
    assert "kinet_session=" in response.headers["set-cookie"]

    with SessionLocal() as session:
        user_session = session.scalars(select(UserSession)).one()
        assert user_session.user_id == user_id
        assert user_session.expires_at - user_session.created_at == SESSION_TTL

    rows = _audits()
    assert [(row.action, row.resource_id) for row in rows] == [("login", str(user_id))]
    assert rows[0].actor_type == "user"
    assert rows[0].actor_id == user_id


def test_wrong_password_returns_invalid_credentials_with_audit_and_count(client):
    user_id = _create_user("user@example.com")

    response = _login(client, "USER@example.com")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"

    rows = _audits()
    assert len(rows) == 1
    assert rows[0].action == "login_failed"
    assert rows[0].actor_type == "system"
    assert rows[0].actor_id is None
    assert rows[0].resource_id == str(user_id)
    assert rows[0].changes == {"email": {"before": None, "after": "user@example.com"}}
    assert "password" not in str(rows[0].changes)

    throttle = _throttle("user@example.com")
    assert throttle.failed_count == 1
    assert throttle.locked_until is None


def test_unknown_email_records_a_failure_without_a_user_id(client):
    response = _login(client, "missing@example.com")

    assert response.status_code == 401
    rows = _audits()
    assert len(rows) == 1
    assert rows[0].resource_id is None
    assert rows[0].changes["email"]["after"] == "missing@example.com"


def test_every_failure_reason_costs_one_hash_and_gets_the_same_error(
    client, monkeypatch
):
    _create_user("wrong@example.com")
    _create_user("invited@example.com", password=None, status="invited")
    _create_user("disabled@example.com", status="disabled")

    real_scrypt = hashlib.scrypt
    calls: list[tuple] = []

    def counting_scrypt(*args, **kwargs):
        calls.append(args)
        return real_scrypt(*args, **kwargs)

    monkeypatch.setattr(hashlib, "scrypt", counting_scrypt)

    cases = [
        ("missing@example.com", PASSWORD),  # no such user
        ("invited@example.com", PASSWORD),  # no password yet
        ("disabled@example.com", PASSWORD),  # correct password, blocked account
        ("wrong@example.com", WRONG_PASSWORD),  # wrong password
    ]
    for email, password in cases:
        before = len(calls)
        response = _login(client, email, password)
        assert response.status_code == 401
        error = response.json()["error"]
        assert error["code"] == "INVALID_CREDENTIALS"
        assert error["params"] == {}
        assert error["request_id"]
        assert len(calls) == before + 1

    assert [row.action for row in _audits()] == ["login_failed"] * 4


def test_concurrent_bad_logins_stop_at_five_failures():
    email = "race@example.com"
    _create_user(email)
    statuses: list[int] = []
    barrier = threading.Barrier(8)

    def attempt() -> None:
        with TestClient(app, headers=_ORIGIN) as client:
            barrier.wait()
            statuses.append(_login(client, email).status_code)

    threads = [threading.Thread(target=attempt) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert statuses.count(401) == 5
    assert statuses.count(429) == 3
    assert len([row for row in _audits() if row.action == "login_failed"]) == 5

    throttle = _throttle(email)
    assert throttle.failed_count == 5
    assert throttle.locked_until is not None


def test_a_locked_pair_is_rejected_without_hashing_or_auditing(client, monkeypatch):
    _create_user("locked@example.com")
    with SessionLocal() as session:
        now = utcnow()
        session.add(
            LoginThrottle(
                email="locked@example.com",
                ip="testclient",
                failed_count=5,
                window_started_at=now,
                locked_until=now + timedelta(minutes=5),
            )
        )
        session.commit()

    calls: list[tuple] = []
    monkeypatch.setattr(hashlib, "scrypt", lambda *args, **kwargs: calls.append(args))

    response = _login(client, "locked@example.com")

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "LOGIN_THROTTLED"
    assert calls == []
    assert _audits() == []


def test_ip_throttle_covers_many_emails_and_rejects_without_audit(client, monkeypatch):
    checked_passwords = []
    monkeypatch.setattr(
        service,
        "verify_password",
        lambda password, stored: checked_passwords.append(password) or False,
    )

    for attempt in range(100):
        response = _login(client, f"guess-{attempt}@example.com")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"

    throttled = _login(client, "another-address@example.com")
    assert throttled.status_code == 429
    assert throttled.json()["error"]["code"] == "LOGIN_THROTTLED"
    assert len(checked_passwords) == 100
    assert len([row for row in _audits() if row.action == "login_failed"]) == 100


def test_concurrent_ip_failures_are_serialized_at_the_threshold(monkeypatch):
    monkeypatch.setattr(service, "verify_password", lambda password, stored: False)
    with SessionLocal() as session:
        now = utcnow()
        session.add_all(
            [
                LoginThrottle(
                    email=f"prior-{attempt}@example.com",
                    ip="testclient",
                    failed_count=1,
                    window_started_at=now,
                )
                for attempt in range(95)
            ]
        )
        session.commit()

    statuses = []
    barrier = threading.Barrier(12)

    def attempt(number: int) -> None:
        with TestClient(app, headers=_ORIGIN) as concurrent_client:
            barrier.wait()
            statuses.append(
                _login(concurrent_client, f"parallel-{number}@example.com").status_code
            )

    threads = [threading.Thread(target=attempt, args=(number,)) for number in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert statuses.count(401) == 5
    assert statuses.count(429) == 7
    assert len([row for row in _audits() if row.action == "login_failed"]) == 5


def test_unknown_ip_attempts_do_not_share_the_ip_throttle(monkeypatch):
    monkeypatch.setattr(service, "verify_password", lambda password, stored: False)

    codes = []
    for attempt in range(101):
        with SessionLocal() as session:
            result = service.login(
                session,
                LoginRequest(
                    email=f"unknown-{attempt}@example.com", password=WRONG_PASSWORD
                ),
            )
            session.commit()
        codes.append(result.code.name)

    assert codes == ["INVALID_CREDENTIALS"] * 101
    assert len([row for row in _audits() if row.action == "login_failed"]) == 101


def test_the_throttle_window_resets_after_fifteen_minutes(client):
    _create_user("window@example.com")
    with SessionLocal() as session:
        now = utcnow()
        session.add(
            LoginThrottle(
                email="window@example.com",
                ip="testclient",
                failed_count=5,
                window_started_at=now - timedelta(minutes=16),
            )
        )
        session.commit()

    response = _login(client, "window@example.com")

    assert response.status_code == 401
    assert _throttle("window@example.com").failed_count == 1


def test_a_successful_login_resets_the_failure_count(client):
    email = "count-reset@example.com"
    _create_user(email)

    for _ in range(4):
        assert _login(client, email).status_code == 401
    assert _throttle(email).failed_count == 4

    assert _login(client, email, PASSWORD).status_code == 200
    assert _throttle(email).failed_count == 0

    assert _login(client, email).status_code == 401
    assert _throttle(email).failed_count == 1


def test_an_expired_lock_lets_the_correct_password_in(client):
    email = "expired-lock@example.com"
    _create_user(email)
    with SessionLocal() as session:
        now = utcnow()
        session.add(
            LoginThrottle(
                email=email,
                ip="testclient",
                failed_count=5,
                window_started_at=now - timedelta(minutes=5),
                locked_until=now - timedelta(minutes=1),
            )
        )
        session.commit()

    response = _login(client, email, PASSWORD)

    assert response.status_code == 200
    assert _throttle(email).failed_count == 0
    assert _throttle(email).locked_until is None


def test_an_expired_lock_restarts_the_count_inside_the_window(client):
    email = "expired-window@example.com"
    _create_user(email)
    with SessionLocal() as session:
        now = utcnow()
        session.add(
            LoginThrottle(
                email=email,
                ip="testclient",
                failed_count=5,
                window_started_at=now - timedelta(minutes=5),
                locked_until=now - timedelta(minutes=1),
            )
        )
        session.commit()

    response = _login(client, email)

    assert response.status_code == 401
    assert _throttle(email).failed_count == 1


def _racing_login(client, monkeypatch, email: str, race) -> object:
    """Run `race` after the password check, before login finishes.

    This is the C1 window: the other transaction changes the user or its
    sessions; login must re-read the user under its row lock before it can
    create a session.
    """
    real_verify = service.verify_password

    def racing_verify(password: str, stored: str | None) -> bool:
        ok = real_verify(password, stored)
        race()
        return ok

    monkeypatch.setattr(service, "verify_password", racing_verify)
    return _login(client, email, PASSWORD)


def _sessions() -> list[UserSession]:
    with SessionLocal() as session:
        return list(session.scalars(select(UserSession)).all())


def test_login_does_not_survive_a_concurrent_password_change(client, monkeypatch):
    user_id = _create_user("change-race@example.com")

    def change_password() -> None:
        with SessionLocal() as other:
            user = other.get(AppUser, user_id)
            user.password_hash = hash_password("new password here")
            user.updated_at = utcnow()
            other.execute(delete(UserSession).where(UserSession.user_id == user_id))
            other.commit()

    response = _racing_login(
        client, monkeypatch, "change-race@example.com", change_password
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert _sessions() == []
    with SessionLocal() as session:
        user = session.get(AppUser, user_id)
        assert not check_password(PASSWORD, user.password_hash)


def test_login_does_not_survive_a_concurrent_password_reset(client, monkeypatch):
    user_id = _create_user("reset-race@example.com")

    def reset_password() -> None:
        with SessionLocal() as other:
            user = other.get(AppUser, user_id)
            user.password_hash = hash_password("reset password here")
            user.updated_at = utcnow()
            other.execute(delete(UserSession).where(UserSession.user_id == user_id))
            other.commit()

    response = _racing_login(
        client, monkeypatch, "reset-race@example.com", reset_password
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert _sessions() == []


def test_login_does_not_survive_a_concurrent_disable(client, monkeypatch):
    user_id = _create_user("disable-race@example.com")

    def disable() -> None:
        with SessionLocal() as other:
            user = other.get(AppUser, user_id)
            user.status = "disabled"
            user.updated_at = utcnow()
            other.execute(delete(UserSession).where(UserSession.user_id == user_id))
            other.commit()

    response = _racing_login(client, monkeypatch, "disable-race@example.com", disable)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert _sessions() == []


def test_login_after_a_committed_disable_then_enable_is_a_new_login(
    client, monkeypatch
):
    """A re-enable committed before login takes the user lock makes the login valid.

    C1 only rejects a session that outlives a purge. Here both disable and
    enable commit inside the window after `verify_password`, so when login
    locks the row the account is already active again and no purge happened
    after that point. This is an ordinary login on a re-enabled account and it
    must succeed with exactly the new session.
    """
    user_id = _create_user("reenable-race@example.com")

    def disable_then_enable() -> None:
        with SessionLocal() as other:
            user = other.get(AppUser, user_id)
            user.status = "disabled"
            user.updated_at = utcnow()
            other.execute(delete(UserSession).where(UserSession.user_id == user_id))
            other.commit()
        with SessionLocal() as other:
            user = other.get(AppUser, user_id)
            user.status = "active"
            user.updated_at = utcnow()
            other.commit()

    response = _racing_login(
        client, monkeypatch, "reenable-race@example.com", disable_then_enable
    )

    assert response.status_code == 200
    assert len(_sessions()) == 1


def _change_password(client, current: str, new: str = "new password here"):
    return client.post(
        "/api/v1/me/password",
        json={"current_password": current, "new_password": new},
    )


def test_wrong_current_passwords_lock_the_password_change_like_login(client):
    email = "change-throttle@example.com"
    _create_user(email)
    assert _login(client, email, PASSWORD).status_code == 200

    for _ in range(5):
        response = _change_password(client, WRONG_PASSWORD)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert _throttle(email).failed_count == 5

    locked = _change_password(client, PASSWORD)
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "LOGIN_THROTTLED"
    assert _login(client, email, PASSWORD).status_code == 429
    with SessionLocal() as session:
        user = session.scalars(select(AppUser).where(AppUser.email == email)).one()
        assert check_password(PASSWORD, user.password_hash)


def test_a_correct_password_change_resets_the_shared_count(client):
    email = "change-reset@example.com"
    _create_user(email)
    assert _login(client, email, PASSWORD).status_code == 200

    for _ in range(4):
        assert _change_password(client, WRONG_PASSWORD).status_code == 401
    assert _throttle(email).failed_count == 4

    assert _change_password(client, PASSWORD).status_code == 204
    assert _throttle(email).failed_count == 0
    assert _change_password(client, WRONG_PASSWORD).status_code == 401


def test_login_and_password_change_failures_add_up(client):
    email = "shared-count@example.com"
    _create_user(email)
    assert _login(client, email, PASSWORD).status_code == 200

    assert _change_password(client, WRONG_PASSWORD).status_code == 401
    assert _change_password(client, WRONG_PASSWORD).status_code == 401
    assert _login(client, email).status_code == 401
    assert _login(client, email).status_code == 401
    assert _throttle(email).failed_count == 4

    assert _login(client, email).status_code == 401
    assert _change_password(client, PASSWORD).status_code == 429


def test_a_password_change_and_a_login_for_one_user_do_not_deadlock(
    client, monkeypatch
):
    email = "change-login-race@example.com"
    _create_user(email)
    assert _login(client, email, PASSWORD).status_code == 200
    token = client.cookies.get("kinet_session")

    # Pause the login after it holds the (email, IP) counter, before it takes
    # the user row. A change that took the user row first would then wait on the
    # counter while this login waits on the user row: a deadlock.
    real_verify = service.verify_password
    started = threading.Event()
    release = threading.Event()
    paused: list[bool] = []

    def paused_verify(password: str, stored: str | None) -> bool:
        # The first hash is the login's: the login thread starts before the change.
        if not paused:
            paused.append(True)
            started.set()
            release.wait(timeout=10)
        return real_verify(password, stored)

    monkeypatch.setattr(service, "verify_password", paused_verify)
    outcomes: dict[str, int] = {}

    def login_once():
        with TestClient(app, headers=_ORIGIN) as other:
            outcomes["login"] = _login(other, email, PASSWORD).status_code

    def change_once():
        with TestClient(app, headers=_ORIGIN) as other:
            other.cookies.set("kinet_session", token)
            outcomes["change"] = _change_password(other, PASSWORD).status_code

    racer = threading.Thread(target=login_once)
    racer.start()
    assert started.wait(timeout=5)
    changer = threading.Thread(target=change_once)
    changer.start()
    time.sleep(0.5)
    release.set()
    racer.join(timeout=15)
    changer.join(timeout=15)

    assert not racer.is_alive() and not changer.is_alive()
    assert outcomes == {"login": 200, "change": 204}
