from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class AuditLogRead(BaseModel):
    id: UUID
    occurred_at: datetime
    actor_type: str
    actor_id: UUID | None = None
    workspace_id: UUID | None = None
    project_id: UUID | None = None
    resource_type: str
    resource_id: str | None = None
    action: str
    changes: dict[str, Any] = {}
    request_id: str | None = None
    ip: str | None = None
    user_agent: str | None = None


class AuditLogList(BaseModel):
    items: list[AuditLogRead] = []
    next_cursor: str | None = None


@dataclass(frozen=True, slots=True)
class AuditFilters:
    """Filters shared by the workspace and instance audit screens (spec 3.5)."""

    actor_id: UUID | None = None
    resource_type: str | None = None
    project: str | None = None
    occurred_from: datetime | None = None
    occurred_to: datetime | None = None
    request_id: str | None = None
    include_instance: bool = False
