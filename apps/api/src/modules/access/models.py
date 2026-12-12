import uuid
from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    PrimaryKeyConstraint,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from src.core.time import utcnow


class PermissionCatalog(SQLModel, table=True):
    """Seed data: which (resource, action) pairs exist and their scopes."""

    __tablename__ = "permission_catalog"
    __table_args__ = (
        PrimaryKeyConstraint("resource", "action", name="pk_permission_catalog"),
        CheckConstraint(
            "jsonb_typeof(scopes) = 'array'", name="ck_permission_catalog_scopes"
        ),
    )

    resource: str
    action: str
    scopes: list = Field(default_factory=list, sa_column=Column(JSONB, nullable=False))
    has_field_groups: bool = False


class Role(SQLModel, table=True):
    """A named grant set owned by one workspace."""

    __tablename__ = "role"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_role"),
        UniqueConstraint("id", "workspace_id", name="uq_role_id_workspace_id"),
        Index(
            "ux_role_workspace_lower_name",
            "workspace_id",
            text("lower(name)"),
            unique=True,
        ),
    )

    id: UUID = Field(default_factory=uuid.uuid7)
    workspace_id: UUID = Field(
        sa_column_args=(
            ForeignKey(
                "workspace.id", ondelete="RESTRICT", name="fk_role_workspace_id"
            ),
        ),
    )
    name: str
    description: str | None = None
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class RoleGrant(SQLModel, table=True):
    """One (resource, action) grant inside a role, with scope and field groups."""

    __tablename__ = "role_grant"
    __table_args__ = (
        PrimaryKeyConstraint("role_id", "resource", "action", name="pk_role_grant"),
        ForeignKeyConstraint(
            ["resource", "action"],
            ["permission_catalog.resource", "permission_catalog.action"],
            name="fk_role_grant_catalog",
        ),
        CheckConstraint(
            "scope IN ('all', 'own', 'assigned')",
            name="ck_role_grant_scope",
        ),
        CheckConstraint(
            "scope = 'all' "
            "OR (resource IN ('work_item', 'comment') "
            "AND action IN ('read', 'update', 'delete'))",
            name="ck_role_grant_scope_allowed",
        ),
        CheckConstraint(
            "jsonb_typeof(field_groups) = 'array'",
            name="ck_role_grant_field_groups",
        ),
        CheckConstraint(
            "field_groups = '[]'::jsonb "
            "OR (resource = 'work_item' AND action = 'update')",
            name="ck_role_grant_field_groups_allowed",
        ),
    )

    role_id: UUID = Field(
        sa_column_args=(
            ForeignKey("role.id", ondelete="CASCADE", name="fk_role_grant_role"),
        ),
    )
    resource: str
    action: str
    scope: str = "all"
    field_groups: list = Field(
        default_factory=list, sa_column=Column(JSONB, nullable=False)
    )
