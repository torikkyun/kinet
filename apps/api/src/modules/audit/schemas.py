from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from src.core.schemas import ActorType


class AuditResourceType(StrEnum):
    """resource_type values written to audit_log (docs/api-contract.md).

    M3 adds its own names here when it starts writing audit rows.
    """

    USER = "user"
    WORKSPACE = "workspace"
    PROJECT = "project"
    ROLE = "role"
    ROLE_GRANT = "role_grant"
    WORKSPACE_MEMBERSHIP = "workspace_membership"
    PROJECT_MEMBERSHIP = "project_membership"
    INSTANCE_SETTINGS = "instance_settings"
    SMTP_SETTINGS = "smtp_settings"
    EMAIL_TEMPLATE = "email_template"
    STATE = "state"
    LABEL = "label"
    WORK_ITEM = "work_item"
    WORK_ITEM_LINK = "work_item_link"
    COMMENT = "comment"


class AuditLogRead(BaseModel):
    id: UUID
    occurred_at: datetime
    actor_type: ActorType
    actor_id: UUID | None = None
    workspace_id: UUID | None = None
    project_id: UUID | None = None
    resource_type: str
    resource_id: str | None = None
    action: str
    changes: dict[str, Any] = {}
    request_id: str | None = None
    # Records sharing a request, counted after permission and active filters.
    request_count: int = 1
    ip: str | None = None
    user_agent: str | None = None


class AuditLogList(BaseModel):
    items: list[AuditLogRead] = []
    # ID -> display name for the IDs that appear in `items` only (actor,
    # resource, project, role ids in changes). Never a global lookup table.
    names: dict[str, str] = {}
    next_cursor: str | None = None


class AuditActorRead(BaseModel):
    """A distinct actor in the records the caller may see, including revoked users."""

    actor_type: ActorType
    actor_id: UUID | None = None
    name: str


class AuditActorList(BaseModel):
    items: list[AuditActorRead] = []
    next_cursor: str | None = None


@dataclass(frozen=True, slots=True)
class AuditFilters:
    """Filters shared by the workspace and instance audit screens."""

    actor_id: UUID | None = None
    actor_type: ActorType | None = None
    resource_type: AuditResourceType | None = None
    workspace: str | None = None
    project: str | None = None
    occurred_from: datetime | None = None
    occurred_to: datetime | None = None
    request_id: str | None = None
    instance_only: bool = False
