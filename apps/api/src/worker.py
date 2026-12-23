import logging
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from src.core.db import SessionLocal
from src.core.logging import configure_logging
from src.core.time import utcnow
from src.modules.identity import email as identity_email  # noqa: F401 - registers handler
from src.modules.identity.models import LoginThrottle, UserSession
from src.modules.identity.rules import THROTTLE_WINDOW
from src.modules.outbox.models import Outbox
from src.modules.outbox.service import handlers
from src.modules.workspaces import email as workspaces_email  # noqa: F401

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 5
CLEANUP_INTERVAL_SECONDS = 60 * 60
BATCH_SIZE = 10
MAX_ATTEMPTS = 10
_BACKOFF_BASE_MINUTES = 1
_BACKOFF_MAX_MINUTES = 60
_RESET_JOB_TTL = timedelta(hours=1)
# Only `done` jobs are removed; failed ones stay for the failed-email page.
OUTBOX_DONE_RETENTION = timedelta(days=7)


def _backoff(attempts: int) -> timedelta:
    minutes = min(
        _BACKOFF_BASE_MINUTES * (2 ** max(attempts - 1, 0)),
        _BACKOFF_MAX_MINUTES,
    )
    return timedelta(minutes=minutes)


def process_once(
    session: Session,
    *,
    now: datetime | None = None,
    batch_size: int = BATCH_SIZE,
) -> int:
    """Claim and run up to `batch_size` due jobs, one transaction per job.

    Delivery is at-least-once: a job may run again if the worker dies between
    the handler side effect and the commit. Every handler must be idempotent
    (M1 email handlers included).
    """
    moment = now if now is not None else datetime.now(UTC)
    processed = 0
    for _ in range(batch_size):
        job = session.scalars(
            select(Outbox)
            .where(Outbox.status == "pending", Outbox.next_attempt_at <= moment)
            # Reset mail goes last so forgot-password floods cannot delay invites.
            .order_by(Outbox.kind == "password_reset", Outbox.next_attempt_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if job is None:
            break

        if job.kind == "password_reset" and job.created_at < moment - _RESET_JOB_TTL:
            job.status = "done"
            job.last_error = "expired"
            try:
                session.commit()
            except Exception:
                session.rollback()
                raise
            processed += 1
            continue

        job.attempts += 1
        handler = handlers().get(job.kind)
        try:
            if handler is None:
                raise LookupError(f"no handler registered for kind {job.kind!r}")
            with session.begin_nested():
                handler(session, dict(job.payload))
        except Exception as exc:  # noqa: BLE001 - any handler failure is retryable
            job.last_error = f"{type(exc).__name__}: {exc}"[:1000]
            if job.attempts >= MAX_ATTEMPTS:
                job.status = "failed"
            else:
                job.status = "pending"
                job.next_attempt_at = moment + _backoff(job.attempts)
            logger.warning(
                "outbox job failed",
                extra={
                    "context": {
                        "outbox_id": str(job.id),
                        "kind": job.kind,
                        "attempts": job.attempts,
                    }
                },
            )
        else:
            job.status = "done"
            job.last_error = None
            logger.info(
                "outbox job done",
                extra={"context": {"outbox_id": str(job.id), "kind": job.kind}},
            )

        try:
            session.commit()
        except Exception:
            session.rollback()
            raise
        processed += 1
    return processed


def cleanup_expired_rows(session: Session, *, now: datetime | None = None) -> None:
    moment = now if now is not None else utcnow()
    session.execute(
        delete(LoginThrottle).where(
            LoginThrottle.window_started_at <= moment - THROTTLE_WINDOW,
            (LoginThrottle.locked_until.is_(None))
            | (LoginThrottle.locked_until <= moment),
        )
    )
    session.execute(delete(UserSession).where(UserSession.expires_at <= moment))
    session.execute(
        delete(Outbox).where(
            Outbox.status == "done",
            Outbox.created_at < moment - OUTBOX_DONE_RETENTION,
        )
    )


def _run_cleanup() -> None:
    with SessionLocal() as session:
        try:
            cleanup_expired_rows(session)
            session.commit()
        except Exception:
            session.rollback()
            logger.exception("worker cleanup failed")


def run_forever(interval: float = POLL_INTERVAL_SECONDS) -> None:
    logger.info(
        "outbox worker started",
        extra={"context": {"interval_seconds": interval}},
    )
    _run_cleanup()
    next_cleanup = time.monotonic() + CLEANUP_INTERVAL_SECONDS
    try:
        while True:
            # A full batch may leave more due work, so it does not wait for the interval.
            processed = 0
            with SessionLocal() as session:
                try:
                    processed = process_once(session)
                except Exception:
                    session.rollback()
                    logger.exception("outbox worker loop failed")
                else:
                    if processed:
                        logger.info(
                            "outbox batch processed",
                            extra={"context": {"processed": processed}},
                        )
                if time.monotonic() >= next_cleanup:
                    _run_cleanup()
                    next_cleanup = time.monotonic() + CLEANUP_INTERVAL_SECONDS
            if processed < BATCH_SIZE:
                time.sleep(interval)
    except KeyboardInterrupt:
        logger.info("outbox worker stopped")


if __name__ == "__main__":
    configure_logging()
    run_forever()
