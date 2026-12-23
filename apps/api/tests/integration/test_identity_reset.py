import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import event, func, select, update

from src.core.config import settings
from src.core.db import SessionLocal, engine
from src.core.security import generate_token, hash_password, hash_token, verify_password
from src.core.time import utcnow
from src.main import app
from src.modules.audit.models import AuditLog
from src.modules.identity import email as identity_email
from src.modules.identity import service as identity_service
from src.modules.identity.models import (
    AppUser,
    LoginThrottle,
    PasswordResetToken,
    UserSession,
)
from src.modules.identity.rules import FORGOT_PASSWORD_THROTTLE_KEY, UNKNOWN_IP
from src.modules.instance import email as smtp_email
from src.modules.instance.models import SmtpSettings
from src.modules.outbox import service as outbox
from src.modules.outbox.models import Outbox
from src.worker import process_once
from tests.mailpit import MAILPIT_HOST

PASSWORD = "correct horse battery"
NEW_PASSWORD = "another correct horse"
_ORIGIN = {"Origin": "http://localhost:3101"}


def _create_user(
    email: str,
    password: str | None = PASSWORD,
    *,
    status: str = "active",
    locale: str = "vi",
) -> uuid.UUID:
    with SessionLocal() as session:
        now = utcnow()
        user = AppUser(
            email=email,
            name="Person",
            password_hash=hash_password(password) if password is not None else None,
            status=status,
            locale=locale,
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


def _configure_smtp(host: str = MAILPIT_HOST) -> None:
    with SessionLocal() as session:
        session.add(
            SmtpSettings(
                id=1,
                host=host,
                port=1025,
                from_address="kinet@example.com",
                from_name="Kinet",
                use_tls=False,
            )
        )
        session.commit()


def _mailpit_messages() -> list[dict]:
    with urllib.request.urlopen(
        f"http://{MAILPIT_HOST}:8025/api/v1/messages", timeout=5
    ) as response:
        return json.load(response)["messages"]


def test_forgot_password_always_queues_one_normalized_email_job(client):
    _create_user("active@example.com")
    _create_user("invited@example.com", password=None, status="invited")
    _create_user("disabled@example.com", status="disabled")

    for email in (
        "missing@example.com",
        "invited@example.com",
        "disabled@example.com",
        " ACTIVE@example.com ",
    ):
        response = client.post("/api/v1/auth/forgot-password", json={"email": email})
        assert response.status_code == 204
        assert response.content == b""

    assert _rows(PasswordResetToken) == []
    assert [job.payload for job in _rows(Outbox)] == [
        {"email": "missing@example.com"},
        {"email": "invited@example.com"},
        {"email": "disabled@example.com"},
        {"email": "active@example.com"},
    ]

    assert _rows(AuditLog) == []


def test_forgot_password_responses_match_without_querying_users(client):
    _create_user("active@example.com")
    queries = []

    def capture_query(conn, cursor, statement, parameters, context, executemany):
        queries.append(statement.lower())

    event.listen(engine, "before_cursor_execute", capture_query)
    try:
        existing = client.post(
            "/api/v1/auth/forgot-password", json={"email": "active@example.com"}
        )
        missing = client.post(
            "/api/v1/auth/forgot-password", json={"email": "missing@example.com"}
        )
    finally:
        event.remove(engine, "before_cursor_execute", capture_query)

    assert existing.status_code == missing.status_code == 204
    assert existing.content == missing.content == b""
    assert {
        key: value
        for key, value in existing.headers.items()
        if key.lower() != "x-request-id"
    } == {
        key: value
        for key, value in missing.headers.items()
        if key.lower() != "x-request-id"
    }
    assert existing.headers["x-request-id"] != missing.headers["x-request-id"]
    assert not any(re.search(r"\bfrom\s+app_user\b", query) for query in queries)
    assert len(_rows(Outbox)) == 2


def test_worker_completes_unknown_invited_and_disabled_reset_jobs_without_email(
    client, clean_mailpit
):
    _create_user("invited@example.com", password=None, status="invited")
    _create_user("disabled@example.com", status="disabled")
    for email in (
        "missing@example.com",
        "invited@example.com",
        "disabled@example.com",
    ):
        assert (
            client.post(
                "/api/v1/auth/forgot-password", json={"email": email}
            ).status_code
            == 204
        )

    with SessionLocal() as session:
        assert process_once(session, batch_size=10) == 3

    assert all(job.status == "done" for job in _rows(Outbox))
    assert _rows(PasswordResetToken) == []
    messages = _mailpit_messages()
    assert not any(
        email in json.dumps(message)
        for email in (
            "missing@example.com",
            "invited@example.com",
            "disabled@example.com",
        )
        for message in messages
    )


def test_worker_rolls_back_reset_row_when_sending_fails(client, monkeypatch):
    _create_user("active@example.com")
    _configure_smtp()
    assert (
        client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "active@example.com"},
        ).status_code
        == 204
    )

    leaked_tokens = []

    def fail_send(smtp, recipient, subject, body):
        token = re.search(r"#token=([A-Za-z0-9_-]+)", body).group(1)
        leaked_tokens.append(token)
        raise RuntimeError(f"SMTP failed for token {token}")

    monkeypatch.setattr(smtp_email, "send_smtp", fail_send)
    with SessionLocal() as session:
        assert process_once(session) == 1

    job = _rows(Outbox)[0]
    assert job.status == "pending"
    assert job.attempts == 1
    assert job.payload == {"email": "active@example.com"}
    assert leaked_tokens[0] not in job.last_error
    assert "[redacted]" in job.last_error
    assert _rows(PasswordResetToken) == []


def test_worker_sends_only_one_reset_email_within_five_minutes(client, monkeypatch):
    _create_user("active@example.com")
    sent = []
    monkeypatch.setattr(
        identity_email,
        "send_email",
        lambda *args, **kwargs: sent.append(args),
    )

    for _ in range(2):
        assert (
            client.post(
                "/api/v1/auth/forgot-password",
                json={"email": "active@example.com"},
            ).status_code
            == 204
        )
    with SessionLocal() as session:
        assert process_once(session, batch_size=10) == 2

    jobs = _rows(Outbox)
    assert [job.status for job in jobs] == ["done", "done"]
    assert len(_rows(PasswordResetToken)) == 1
    assert len(sent) == 1


def test_reset_token_ttl_is_exactly_one_hour_after_worker_send(client, monkeypatch):
    _create_user("active@example.com")
    assert (
        client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "active@example.com"},
        ).status_code
        == 204
    )
    sent_at = utcnow()
    monkeypatch.setattr(identity_email, "utcnow", lambda: sent_at)
    monkeypatch.setattr(identity_email, "send_email", lambda *args, **kwargs: None)

    with SessionLocal() as session:
        assert process_once(session, now=sent_at + timedelta(seconds=1)) == 1

    reset = _rows(PasswordResetToken)[0]
    assert reset.expires_at - reset.created_at == timedelta(hours=1)


def test_reset_cooldown_allows_a_new_email_after_five_minutes(client, monkeypatch):
    _create_user("active@example.com")
    sent = []
    now = [utcnow()]
    monkeypatch.setattr(identity_email, "utcnow", lambda: now[0])
    monkeypatch.setattr(
        identity_email,
        "send_email",
        lambda *args, **kwargs: sent.append(args),
    )

    assert (
        client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "active@example.com"},
        ).status_code
        == 204
    )
    now[0] = utcnow()
    with SessionLocal() as session:
        assert process_once(session, now=now[0] + timedelta(seconds=1)) == 1

    now[0] += timedelta(minutes=5, seconds=1)
    assert (
        client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "active@example.com"},
        ).status_code
        == 204
    )
    with SessionLocal() as session:
        assert process_once(session, now=now[0]) == 1

    assert len(sent) == 2
    assert len(_rows(PasswordResetToken)) == 2


def test_reset_job_older_than_one_hour_is_dropped(client):
    _create_user("active@example.com")
    with SessionLocal() as session:
        job = outbox.enqueue(session, "password_reset", {"email": "active@example.com"})
        job.created_at = utcnow() - timedelta(hours=1, seconds=1)
        job.next_attempt_at = utcnow() - timedelta(hours=1)
        session.commit()
        job_id = job.id

    with SessionLocal() as session:
        assert process_once(session, now=utcnow()) == 1

    with SessionLocal() as session:
        job = session.get(Outbox, job_id)
        assert job.status == "done"
        assert job.attempts == 0
        assert job.last_error == "expired"
    assert _rows(PasswordResetToken) == []


def test_real_worker_process_sends_reset_email_in_both_locales_and_links_work(
    client, clean_mailpit
):
    recipients = ("worker-mailpit-vi@example.com", "worker-mailpit-en@example.com")
    user_ids = {
        "vi": _create_user(recipients[0], password=PASSWORD, locale="vi"),
        "en": _create_user(recipients[1], password=PASSWORD, locale="en"),
    }
    _configure_smtp()
    for recipient in recipients:
        request = client.post(
            "/api/v1/auth/forgot-password",
            json={"email": recipient.upper()},
        )
        assert request.status_code == 204
    job_ids = {job.id for job in _rows(Outbox)}

    api_root = Path(__file__).resolve().parents[2]
    worker = subprocess.Popen(
        [sys.executable, "-m", "src.worker"],
        cwd=api_root,
        env=os.environ.copy(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    details = {}
    try:
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            if worker.poll() is not None:
                raise AssertionError("python -m src.worker exited unexpectedly")
            with SessionLocal() as session:
                done = all(
                    (job := session.get(Outbox, job_id)) is not None
                    and job.status == "done"
                    for job_id in job_ids
                )
            for message in _mailpit_messages():
                for recipient in recipients:
                    if recipient not in json.dumps(message):
                        continue
                    message_id = message.get("ID") or message.get("id")
                    with urllib.request.urlopen(
                        f"http://{MAILPIT_HOST}:8025/api/v1/message/{message_id}",
                        timeout=5,
                    ) as response:
                        details[recipient] = json.load(response)
            if done and len(details) == 2:
                break
            time.sleep(0.25)
        else:
            raise AssertionError("worker did not deliver both reset emails")
    finally:
        worker.terminate()
        try:
            worker.wait(timeout=5)
        except subprocess.TimeoutExpired:
            worker.kill()
            worker.wait(timeout=5)

    for locale, recipient in zip(("vi", "en"), recipients, strict=True):
        detail = details[recipient]
        body = "\n".join(
            str(detail.get(key, "")) for key in ("HTML", "Text", "html", "text")
        )
        expected_subject = (
            "Đặt lại mật khẩu Kinet" if locale == "vi" else "Reset your Kinet password"
        )
        assert detail["Subject"] == expected_subject
        greeting = "Xin chào Person" if locale == "vi" else "Hi Person"
        assert greeting in body
        match = re.search(
            rf"{re.escape(settings.public_url)}/reset#token=([A-Za-z0-9_-]+)",
            body,
        )
        assert match, body
        response = _reset(client, match.group(1))
        assert response.status_code == 204
        with SessionLocal() as session:
            user = session.get(AppUser, user_ids[locale])
            assert verify_password(NEW_PASSWORD, user.password_hash)


def test_password_reset_email_uses_the_users_english_locale(client, clean_mailpit):
    _create_user("reset-en@example.com", locale="en")
    _configure_smtp()
    assert (
        client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "reset-en@example.com"},
        ).status_code
        == 204
    )
    with SessionLocal() as session:
        assert process_once(session) == 1

    message = next(
        item
        for item in _mailpit_messages()
        if "reset-en@example.com" in json.dumps(item)
    )
    message_id = message.get("ID") or message.get("id")
    with urllib.request.urlopen(
        f"http://{MAILPIT_HOST}:8025/api/v1/message/{message_id}", timeout=5
    ) as response:
        detail = json.load(response)
    body = "\n".join(
        str(detail.get(key, "")) for key in ("HTML", "Text", "html", "text")
    )
    assert "Hi Person" in body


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


def test_a_password_change_cancels_a_reset_link_issued_before_it(client):
    user_id = _create_user("changer@example.com")
    token = generate_token()
    _add_reset(user_id, token)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "changer@example.com", "password": PASSWORD},
    )
    assert login.status_code == 200

    changed = client.post(
        "/api/v1/me/password",
        json={"current_password": PASSWORD, "new_password": "third correct horse"},
    )
    assert changed.status_code == 204

    response = _reset(client, token)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "TOKEN_INVALID"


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


def test_concurrent_forgot_requests_queue_jobs_but_worker_sends_once(
    client, monkeypatch
):
    _create_user("active@example.com")
    real_enqueue = outbox.enqueue
    sent = []

    def slow_enqueue(session, kind, payload=None):
        # Widen the window so the requests overlap while each writes its own job.
        time.sleep(0.1)
        return real_enqueue(session, kind, payload)

    monkeypatch.setattr(outbox, "enqueue", slow_enqueue)
    monkeypatch.setattr(
        identity_email,
        "send_email",
        lambda *args, **kwargs: sent.append(args),
    )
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

    assert _rows(PasswordResetToken) == []
    assert len(_rows(Outbox)) == 4
    with SessionLocal() as session:
        assert process_once(session, batch_size=10) == 4

    assert len(_rows(PasswordResetToken)) == 1
    assert len(sent) == 1
    assert all(job.status == "done" for job in _rows(Outbox))


_FORGOT_URL = "/api/v1/auth/forgot-password"


def _reset_job_count() -> int:
    with SessionLocal() as session:
        return session.scalar(
            select(func.count())
            .select_from(Outbox)
            .where(Outbox.kind == "password_reset")
        )


def _forgot(client, email: str = "anyone@example.com"):
    return client.post(_FORGOT_URL, json={"email": email})


def _exhaust_forgot_budget(client) -> None:
    for _ in range(30):
        assert _forgot(client).status_code == 204


def test_the_31st_forgot_password_request_from_one_ip_is_throttled(client):
    _exhaust_forgot_budget(client)
    queued = _reset_job_count()

    response = _forgot(client)

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "TOO_MANY_REQUESTS"
    assert _reset_job_count() == queued


def test_throttled_forgot_password_answers_the_same_for_known_and_unknown_emails(
    client,
):
    _create_user("known-reset@example.com")
    _exhaust_forgot_budget(client)

    for email in ("known-reset@example.com", "unknown-reset@example.com"):
        response = _forgot(client, email)
        assert response.status_code == 429
        assert response.json()["error"]["code"] == "TOO_MANY_REQUESTS"


def test_forgot_password_budget_returns_after_the_window(client):
    _exhaust_forgot_budget(client)
    with SessionLocal() as session:
        session.execute(
            update(LoginThrottle)
            .where(LoginThrottle.email == FORGOT_PASSWORD_THROTTLE_KEY)
            .values(window_started_at=utcnow() - timedelta(minutes=16))
        )
        session.commit()

    assert _forgot(client).status_code == 204


def test_a_throttled_forgot_password_does_not_block_login(client):
    _create_user("login-after-reset@example.com")
    _exhaust_forgot_budget(client)
    assert _forgot(client).status_code == 429

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "login-after-reset@example.com", "password": PASSWORD},
    )

    assert response.status_code == 200


def test_another_ip_has_its_own_forgot_password_budget(client, monkeypatch):
    _exhaust_forgot_budget(client)
    monkeypatch.setattr(identity_service, "_request_ip", lambda: "203.0.113.9")

    assert _forgot(client).status_code == 204


def test_requests_without_a_peer_address_are_not_throttled(client, monkeypatch):
    monkeypatch.setattr(identity_service, "_request_ip", lambda: UNKNOWN_IP)

    for _ in range(31):
        assert _forgot(client).status_code == 204


def test_forgot_password_counter_stays_out_of_the_login_ip_total(client):
    _forgot(client)
    with SessionLocal() as session:
        session.execute(
            update(LoginThrottle)
            .where(LoginThrottle.email == FORGOT_PASSWORD_THROTTLE_KEY)
            .values(failed_count=100)
        )
        session.commit()
    _create_user("ip-total@example.com")

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "ip-total@example.com", "password": "wrong password"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"
