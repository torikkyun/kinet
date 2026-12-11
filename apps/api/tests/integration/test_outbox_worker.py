from datetime import UTC, datetime

from src.core.db import SessionLocal
from src.modules.outbox.models import Outbox
from src.modules.outbox.service import enqueue
from src.worker import process_once, register_handler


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
