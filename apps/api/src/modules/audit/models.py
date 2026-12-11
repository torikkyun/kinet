import uuid
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, Column, DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(UTC)


class AuditLog(SQLModel, table=True):
    """Append-only audit record. Spec 5.2; guarded by a DB trigger."""

    __tablename__ = "audit_log"
    __table_args__ = (
        CheckConstraint(
            "actor_type IN ('user', 'system', 'agent')",
            name="ck_audit_log_actor_type",
        ),
    )

    id: UUID = Field(default_factory=uuid.uuid7, primary_key=True)
    occurred_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True),
    )
    actor_type: str = Field(default="system", index=True)
    actor_id: UUID | None = Field(default=None, index=True)
    workspace_id: UUID | None = Field(default=None, index=True)
    project_id: UUID | None = Field(default=None, index=True)
    resource_type: str = Field(index=True)
    resource_id: str | None = Field(default=None, index=True)
    action: str = Field(index=True)
    changes: dict = Field(default_factory=dict, sa_column=Column(JSONB, nullable=False))
    request_id: str | None = Field(default=None, index=True)
    ip: str | None = Field(default=None)
    user_agent: str | None = Field(default=None)
