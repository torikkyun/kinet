from typing import Any, Mapping
from uuid import UUID

from sqlalchemy.orm import Session

from src.core.context import get_request_context
from src.core.security import is_sensitive_field, strip_sensitive
from src.modules.audit.models import AuditLog


def diff_changes(
    before: Mapping[str, Any] | None, after: Mapping[str, Any] | None
) -> dict[str, dict[str, Any]]:
    """Field-level before/after diff, with sensitive fields dropped entirely."""
    before = before or {}
    after = after or {}
    changes: dict[str, dict[str, Any]] = {}
    for field in sorted(set(before) | set(after)):
        if is_sensitive_field(str(field)):
            continue
        old = before.get(field)
        new = after.get(field)
        if old == new:
            continue
        clean_old = strip_sensitive(old)
        clean_new = strip_sensitive(new)
        if clean_old == clean_new:
            # The only change was inside a redacted field.
            continue
        changes[str(field)] = {"before": clean_old, "after": clean_new}
    return changes


def _as_uuid(value: UUID | str | None) -> UUID | None:
    if value is None or isinstance(value, UUID):
        return value
    return UUID(str(value))


def record(
    session: Session,
    resource_type: str,
    resource_id: UUID | str | None,
    action: str,
    before: Mapping[str, Any] | None,
    after: Mapping[str, Any] | None,
    workspace_id: UUID | str | None = None,
    project_id: UUID | str | None = None,
) -> None:
    """Add one audit row for one changed entity. Never commits.

    The caller's transaction owns the row, so a failed request leaves no audit
    traces (spec 5.3).
    """
    context = get_request_context()
    actor = context.actor if context is not None else None
    session.add(
        AuditLog(
            actor_type=actor.actor_type if actor is not None else "system",
            actor_id=actor.actor_id if actor is not None else None,
            workspace_id=_as_uuid(workspace_id),
            project_id=_as_uuid(project_id),
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            action=action,
            changes=diff_changes(before, after),
            request_id=context.request_id if context is not None else None,
            ip=context.ip if context is not None else None,
            user_agent=context.user_agent if context is not None else None,
        )
    )
