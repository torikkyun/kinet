import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.db import SessionLocal
from src.core.logging import configure_logging
from src.modules.outbox.models import Outbox

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 5
BATCH_SIZE = 10
MAX_ATTEMPTS = 5
_BACKOFF_BASE_SECONDS = 5
_BACKOFF_MAX_SECONDS = 300

Handler = Callable[[dict[str, Any]], None]

_handlers: dict[str, Handler] = {}


def register_handler(kind: str) -> Callable[[Handler], Handler]:
    """Register the function that handles one outbox kind.

    TODO(M1): register the real email handlers. Phase 0 only ships the registry.
    """

    def decorator(function: Handler) -> Handler:
        _handlers[kind] = function
        return function

    return decorator


def handlers() -> dict[str, Handler]:
    return dict(_handlers)


def _backoff(attempts: int) -> timedelta:
    seconds = min(
        _BACKOFF_BASE_SECONDS * (2 ** max(attempts - 1, 0)), _BACKOFF_MAX_SECONDS
    )
    return timedelta(seconds=seconds)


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
            .order_by(Outbox.next_attempt_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if job is None:
            break

        job.attempts += 1
        handler = _handlers.get(job.kind)
        try:
            if handler is None:
                raise LookupError(f"no handler registered for kind {job.kind!r}")
            handler(dict(job.payload))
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


def run_forever(interval: float = POLL_INTERVAL_SECONDS) -> None:
    logger.info(
        "outbox worker started",
        extra={"context": {"interval_seconds": interval}},
    )
    try:
        while True:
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
            time.sleep(interval)
    except KeyboardInterrupt:
        logger.info("outbox worker stopped")


if __name__ == "__main__":
    configure_logging()
    run_forever()
