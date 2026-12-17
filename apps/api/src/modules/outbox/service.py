from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Mapping

from sqlalchemy.orm import Session

from src.modules.outbox.models import Outbox

# Handlers live outside the worker module on purpose: `python -m src.worker`
# loads worker.py as `__main__`, so a registry defined there would be a second,
# empty copy while handler modules register into `src.worker` (K10).
Handler = Callable[[Session, dict[str, Any]], None]

_handlers: dict[str, Handler] = {}


def register_handler(kind: str) -> Callable[[Handler], Handler]:
    """Register the function that handles one outbox kind."""

    def decorator(function: Handler) -> Handler:
        _handlers[kind] = function
        return function

    return decorator


def handlers() -> dict[str, Handler]:
    return dict(_handlers)


def enqueue(
    session: Session, kind: str, payload: Mapping[str, Any] | None = None
) -> Outbox:
    """Add a background job to the caller's transaction. Never commits."""
    job = Outbox(
        kind=kind,
        payload=dict(payload or {}),
        status="pending",
        attempts=0,
        next_attempt_at=datetime.now(UTC),
    )
    session.add(job)
    return job
