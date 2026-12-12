import uuid
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    PrimaryKeyConstraint,
    Text,
    UniqueConstraint,
)
from sqlmodel import Field, SQLModel

from src.core.time import utcnow


class Workspace(SQLModel, table=True):
    """Top isolation unit. Slug is immutable after creation."""

    __tablename__ = "workspace"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_workspace"),
        UniqueConstraint("slug", name="uq_workspace_slug"),
        CheckConstraint("slug ~ '^[a-z0-9-]{2,40}$'", name="ck_workspace_slug_format"),
    )

    id: UUID = Field(default_factory=uuid.uuid7)
    name: str
    slug: str
    archived_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class Project(SQLModel, table=True):
    """A project inside exactly one workspace. Key is immutable."""

    __tablename__ = "project"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_project"),
        UniqueConstraint("workspace_id", "key", name="uq_project_workspace_key"),
        UniqueConstraint("id", "workspace_id", name="uq_project_id_workspace_id"),
        CheckConstraint("key ~ '^[A-Z][A-Z0-9]{1,9}$'", name="ck_project_key_format"),
        Index("ix_project_workspace_id", "workspace_id"),
    )

    id: UUID = Field(default_factory=uuid.uuid7)
    workspace_id: UUID = Field(
        sa_column_args=(
            ForeignKey(
                "workspace.id", ondelete="RESTRICT", name="fk_project_workspace_id"
            ),
        ),
    )
    key: str
    name: str
    description: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    start_date: date | None = Field(default=None, sa_column=Column(Date, nullable=True))
    target_date: date | None = Field(
        default=None, sa_column=Column(Date, nullable=True)
    )
    archived_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class WorkspaceMembership(SQLModel, table=True):
    """Membership of a user in a workspace; the role may be empty."""

    __tablename__ = "workspace_membership"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "workspace_id", name="pk_workspace_membership"),
        ForeignKeyConstraint(
            ["role_id", "workspace_id"],
            ["role.id", "role.workspace_id"],
            ondelete="RESTRICT",
            name="fk_workspace_membership_role",
        ),
        Index("ix_workspace_membership_workspace_id", "workspace_id"),
        Index("ix_workspace_membership_role_id", "role_id"),
    )

    user_id: UUID = Field(
        sa_column_args=(
            ForeignKey(
                "app_user.id",
                ondelete="RESTRICT",
                name="fk_workspace_membership_user_id",
            ),
        ),
    )
    workspace_id: UUID = Field(
        sa_column_args=(
            ForeignKey(
                "workspace.id",
                ondelete="RESTRICT",
                name="fk_workspace_membership_workspace_id",
            ),
        ),
    )
    role_id: UUID | None = None


class ProjectMembership(SQLModel, table=True):
    """Per-project role override; the role is mandatory here."""

    __tablename__ = "project_membership"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "project_id", name="pk_project_membership"),
        ForeignKeyConstraint(
            ["user_id", "workspace_id"],
            ["workspace_membership.user_id", "workspace_membership.workspace_id"],
            ondelete="CASCADE",
            name="fk_project_membership_membership",
        ),
        ForeignKeyConstraint(
            ["project_id", "workspace_id"],
            ["project.id", "project.workspace_id"],
            ondelete="CASCADE",
            name="fk_project_membership_project",
        ),
        ForeignKeyConstraint(
            ["role_id", "workspace_id"],
            ["role.id", "role.workspace_id"],
            ondelete="RESTRICT",
            name="fk_project_membership_role",
        ),
        Index("ix_project_membership_project_id", "project_id"),
        Index("ix_project_membership_role_id", "role_id"),
    )

    user_id: UUID
    project_id: UUID
    workspace_id: UUID
    role_id: UUID


class Invitation(SQLModel, table=True):
    """Pending activation mail. One row per (user, workspace)."""

    __tablename__ = "invitation"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "workspace_id", name="pk_invitation"),
        UniqueConstraint("id", name="uq_invitation_id"),
        UniqueConstraint("token_hash", name="uq_invitation_token_hash"),
        ForeignKeyConstraint(
            ["user_id", "workspace_id"],
            ["workspace_membership.user_id", "workspace_membership.workspace_id"],
            ondelete="CASCADE",
            name="fk_invitation_membership",
        ),
        CheckConstraint("locale IN ('vi', 'en')", name="ck_invitation_locale"),
        Index("ix_invitation_workspace_id", "workspace_id"),
    )

    id: UUID = Field(default_factory=uuid.uuid7)
    user_id: UUID
    workspace_id: UUID
    invited_by_id: UUID = Field(
        sa_column_args=(
            ForeignKey(
                "app_user.id", ondelete="RESTRICT", name="fk_invitation_invited_by"
            ),
        ),
    )
    token_hash: str | None = None
    locale: str = "vi"
    expires_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    used_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
