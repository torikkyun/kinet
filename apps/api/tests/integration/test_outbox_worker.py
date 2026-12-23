from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from src import worker
from src.core.db import SessionLocal
from src.core.security import hash_password
from src.core.time import utcnow
from src.modules.identity.models import (
    AppUser,
    LoginThrottle,
    PasswordResetToken,
    UserSession,
)
from src.modules.outbox.models import Outbox
from src.modules.outbox.service import enqueue, handlers, register_handler
from src.worker import MAX_ATTEMPTS, _backoff, cleanup_expired_rows, process_once


def test_worker_uses_the_registry_from_the_outbox_service():
    @register_handler("test.shared-registry")
    def handler(session, payload):
        return None

    assert handlers()["test.shared-registry"] is handler


def test_worker_processes_a_due_job_once():
    handled = []

    @register_handler("test.roundtrip")
    def handler(session, payload):
        handled.append(payload)

    with SessionLocal() as session:
        job = enqueue(session, "test.roundtrip", {"n": 1})
        session.commit()
        job_id = job.id

    with SessionLocal() as session:
        assert process_once(session) == 1

    assert handled == [{"n": 1}]
    with SessionLocal() as session:
        row = session.get(Outbox, job_id)
        assert row.status == "done"
        assert row.attempts == 1
        assert row.last_error is None


def test_worker_commits_each_job_when_a_later_job_fails():
    @register_handler("test.batch-first")
    def first(session, payload):
        return None

    @register_handler("test.batch-second")
    def second(session, payload):
        raise RuntimeError("second job failed")

    now = datetime.now(UTC)
    with SessionLocal() as session:
        first_job = enqueue(session, "test.batch-first", {})
        first_job.next_attempt_at = now - timedelta(seconds=2)
        second_job = enqueue(session, "test.batch-second", {})
        second_job.next_attempt_at = now - timedelta(seconds=1)
        session.commit()
        first_id = first_job.id
        second_id = second_job.id

    with SessionLocal() as session:
        assert process_once(session, now=now, batch_size=10) == 2

    with SessionLocal() as session:
        first_row = session.get(Outbox, first_id)
        second_row = session.get(Outbox, second_id)
        assert first_row.status == "done"
        assert second_row.status == "pending"
        assert second_row.attempts == 1
        assert "second job failed" in second_row.last_error


def test_handler_failure_rolls_back_partial_rows_but_persists_retry_state():
    with SessionLocal() as session:
        user = AppUser(
            email="partial@example.com",
            name="Person",
            password_hash=hash_password("correct horse battery"),
            status="active",
        )
        session.add(user)
        session.commit()
        user_id = user.id

    @register_handler("test.partial-write")
    def handler(session, payload):
        session.add(PasswordResetToken(user_id=user_id))
        session.flush()
        raise RuntimeError("handler failed after inserting a row")

    with SessionLocal() as session:
        job = enqueue(session, "test.partial-write", {})
        session.commit()
        job_id = job.id
        now = job.next_attempt_at

    with SessionLocal() as session:
        assert process_once(session, now=now) == 1

    with SessionLocal() as session:
        assert session.scalars(select(PasswordResetToken)).all() == []
        job = session.get(Outbox, job_id)
        assert job.status == "pending"
        assert job.attempts == 1
        assert job.next_attempt_at == now + timedelta(minutes=1)
        assert "handler failed after inserting a row" in job.last_error


def test_worker_marks_a_job_failed_after_ten_attempts_with_exponential_backoff():
    @register_handler("test.never-succeeds")
    def handler(session, payload):
        raise RuntimeError("never succeeds")

    with SessionLocal() as session:
        job = enqueue(session, "test.never-succeeds", {})
        session.commit()
        job_id = job.id
        now = job.next_attempt_at

    for attempt in range(1, MAX_ATTEMPTS + 1):
        with SessionLocal() as session:
            assert process_once(session, now=now) == 1
        with SessionLocal() as session:
            row = session.get(Outbox, job_id)
            assert row.attempts == attempt
            assert "never succeeds" in row.last_error
            if attempt < MAX_ATTEMPTS:
                delay = _backoff(attempt)
                assert delay == timedelta(minutes=min(2 ** (attempt - 1), 60))
                assert row.status == "pending"
                assert row.next_attempt_at == now + delay
                now = row.next_attempt_at
            else:
                assert row.status == "failed"


def test_worker_retries_a_failed_job_with_backoff():
    @register_handler("test.always-fails")
    def handler(session, payload):
        raise RuntimeError("smtp is down")

    with SessionLocal() as session:
        job = enqueue(session, "test.always-fails", {})
        session.commit()
        job_id = job.id
        now = job.next_attempt_at

    with SessionLocal() as session:
        assert process_once(session, now=now) == 1

    with SessionLocal() as session:
        row = session.get(Outbox, job_id)
        assert row.status == "pending"
        assert row.attempts == 1
        assert "smtp is down" in row.last_error
        assert row.next_attempt_at == now + timedelta(minutes=1)

    with SessionLocal() as session:
        assert process_once(session, now=now) == 0


def test_worker_cleanup_removes_expired_throttles_and_sessions():
    now = utcnow()
    with SessionLocal() as session:
        user = AppUser(
            email="cleanup@example.com",
            name="Person",
            status="active",
            password_hash=hash_password("correct horse battery"),
        )
        session.add(user)
        session.flush()
        expired_session = UserSession(
            user_id=user.id,
            token_hash="expired",
            created_at=now - timedelta(days=31),
            last_used_at=now - timedelta(days=31),
            expires_at=now - timedelta(seconds=1),
        )
        live_session = UserSession(
            user_id=user.id,
            token_hash="live",
            created_at=now,
            last_used_at=now,
            expires_at=now + timedelta(days=1),
        )
        expired_throttle = LoginThrottle(
            email="old@example.com",
            ip="192.0.2.1",
            failed_count=1,
            window_started_at=now - timedelta(minutes=16),
        )
        locked_throttle = LoginThrottle(
            email="locked@example.com",
            ip="192.0.2.1",
            failed_count=5,
            window_started_at=now - timedelta(minutes=16),
            locked_until=now + timedelta(minutes=1),
        )
        recent_reset = PasswordResetToken(
            user_id=user.id,
            token_hash="still-valid",
            created_at=now,
            expires_at=now + timedelta(hours=1),
        )
        session.add_all(
            [
                expired_session,
                live_session,
                expired_throttle,
                locked_throttle,
                recent_reset,
            ]
        )
        session.commit()
        expired_session_id = expired_session.id
        live_session_id = live_session.id
        reset_id = recent_reset.id

    with SessionLocal() as session:
        cleanup_expired_rows(session, now=now)
        session.commit()

    with SessionLocal() as session:
        assert session.get(UserSession, expired_session_id) is None
        assert session.get(UserSession, live_session_id) is not None
        assert session.get(PasswordResetToken, reset_id) is not None
        assert session.get(LoginThrottle, ("old@example.com", "192.0.2.1")) is None
        assert (
            session.get(LoginThrottle, ("locked@example.com", "192.0.2.1")) is not None
        )


def test_worker_cleans_expired_rows_before_polling_at_startup(monkeypatch):
    events = []

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def commit(self):
            events.append("commit")

        def rollback(self):
            events.append("rollback")

    monkeypatch.setattr(worker, "SessionLocal", Session)
    monkeypatch.setattr(
        worker, "cleanup_expired_rows", lambda session: events.append("cleanup")
    )
    monkeypatch.setattr(
        worker, "process_once", lambda session: events.append("poll") or 0
    )
    monkeypatch.setattr(worker.time, "monotonic", lambda: 0)

    def stop_after_first_poll(interval):
        raise KeyboardInterrupt

    monkeypatch.setattr(worker.time, "sleep", stop_after_first_poll)

    worker.run_forever()

    assert events == ["cleanup", "commit", "poll"]


def test_worker_cleanup_deletes_only_old_done_outbox_jobs():
    now = utcnow()

    def job(status: str, age: timedelta) -> Outbox:
        return Outbox(
            kind="invite",
            payload={},
            status=status,
            attempts=1,
            next_attempt_at=now,
            created_at=now - age,
        )

    with SessionLocal() as session:
        old_done = job("done", timedelta(days=8))
        new_done = job("done", timedelta(days=6))
        old_pending = job("pending", timedelta(days=30))
        old_failed = job("failed", timedelta(days=30))
        session.add_all([old_done, new_done, old_pending, old_failed])
        session.commit()
        ids = {
            "old_done": old_done.id,
            "new_done": new_done.id,
            "old_pending": old_pending.id,
            "old_failed": old_failed.id,
        }

    with SessionLocal() as session:
        cleanup_expired_rows(session, now=now)
        session.commit()

    with SessionLocal() as session:
        remaining = set(session.scalars(select(Outbox.id)).all())
    assert remaining == {ids["new_done"], ids["old_pending"], ids["old_failed"]}


def test_an_invite_queued_after_fifteen_reset_jobs_is_handled_in_the_first_batch(
    monkeypatch,
):
    seen: list[str] = []
    monkeypatch.setattr(
        worker,
        "handlers",
        lambda: {
            "password_reset": lambda session, payload: seen.append("reset"),
            "invite": lambda session, payload: seen.append("invite"),
        },
    )
    with SessionLocal() as session:
        for index in range(15):
            enqueue(session, "password_reset", {"email": f"reset{index}@example.com"})
        enqueue(session, "invite", {"email": "invitee@example.com"})
        session.commit()

    with SessionLocal() as session:
        assert process_once(session) == worker.BATCH_SIZE

    assert "invite" in seen


def _drive_run_forever(monkeypatch, outcomes: list) -> list[float]:
    sleeps: list[float] = []
    queue = list(outcomes)

    def fake_process_once(session, **_):
        outcome = queue.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(worker, "process_once", fake_process_once)
    monkeypatch.setattr(worker, "_run_cleanup", lambda: None)
    monkeypatch.setattr(worker.time, "sleep", sleeps.append)
    worker.run_forever(interval=7)
    assert queue == []
    return sleeps


def test_run_forever_runs_a_full_batch_again_without_waiting(monkeypatch):
    sleeps = _drive_run_forever(
        monkeypatch,
        [worker.BATCH_SIZE, worker.BATCH_SIZE, 3, KeyboardInterrupt()],
    )

    assert sleeps == [7]


def test_run_forever_waits_after_a_failed_batch(monkeypatch):
    sleeps = _drive_run_forever(
        monkeypatch,
        [worker.BATCH_SIZE, RuntimeError("boom"), KeyboardInterrupt()],
    )

    assert sleeps == [7]
