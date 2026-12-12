from datetime import UTC, datetime, timedelta

from src.core.db import SessionLocal
from src.modules.outbox.models import Outbox
from src.modules.outbox.service import enqueue, handlers, register_handler
from src.worker import MAX_ATTEMPTS, process_once


def test_worker_uses_the_registry_from_the_outbox_service():
    @register_handler("test.shared-registry")
    def handler(payload):
        return None

    assert handlers()["test.shared-registry"] is handler


def test_worker_processes_a_due_job_once():
    handled = []

    @register_handler("test.roundtrip")
    def handler(payload):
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
    def first(payload):
        return None

    @register_handler("test.batch-second")
    def second(payload):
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


def test_worker_marks_a_job_failed_after_max_attempts():
    @register_handler("test.never-succeeds")
    def handler(payload):
        raise RuntimeError("never succeeds")

    with SessionLocal() as session:
        job = enqueue(session, "test.never-succeeds", {})
        session.commit()
        job_id = job.id

    base = datetime.now(UTC)
    for attempt in range(MAX_ATTEMPTS):
        with SessionLocal() as session:
            assert process_once(session, now=base + timedelta(hours=attempt + 1)) == 1

    with SessionLocal() as session:
        row = session.get(Outbox, job_id)
        assert row.status == "failed"
        assert row.attempts == MAX_ATTEMPTS
        assert "never succeeds" in row.last_error


def test_worker_retries_a_failed_job_with_backoff():
    @register_handler("test.always-fails")
    def handler(payload):
        raise RuntimeError("smtp is down")

    with SessionLocal() as session:
        job = enqueue(session, "test.always-fails", {})
        session.commit()
        job_id = job.id

    now = datetime.now(UTC)
    with SessionLocal() as session:
        assert process_once(session, now=now) == 1

    with SessionLocal() as session:
        row = session.get(Outbox, job_id)
        assert row.status == "pending"
        assert row.attempts == 1
        assert "smtp is down" in row.last_error
        assert row.next_attempt_at > now

    # The backoff means the same instant does not pick it up again.
    with SessionLocal() as session:
        assert process_once(session, now=now) == 0
