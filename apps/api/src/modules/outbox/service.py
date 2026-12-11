from datetime import UTC, datetime
from typing import Any, Mapping

from sqlalchemy.orm import Session

from src.modules.outbox.models import Outbox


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
