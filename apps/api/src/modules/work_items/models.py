import uuid
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    PrimaryKeyConstraint,
    Text,
    UniqueConstraint,
    text,
)
from sqlmodel import Field, SQLModel

from src.core.time import utcnow


class State(SQLModel, table=True):
    """Workflow status of a project. Category is fixed after creation."""

    __tablename__ = "state"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_state"),
        UniqueConstraint("id", "project_id", name="uq_state_id_project_id"),
        Index(
            "ux_state_project_lower_name",
            "project_id",
            text("lower(name)"),
            unique=True,
        ),
        CheckConstraint(
            "category IN ('backlog', 'unstarted', 'started', 'completed', 'canceled')",
            name="ck_state_category",
        ),
    )

    id: UUID = Field(default_factory=uuid.uuid7)
    project_id: UUID = Field(
        sa_column_args=(
            ForeignKey("project.id", ondelete="RESTRICT", name="fk_state_project_id"),
        ),
    )
    name: str
    category: str
    position: int
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class Label(SQLModel, table=True):
    """Tag that can be put on work items in one project."""

    __tablename__ = "label"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_label"),
        UniqueConstraint("id", "project_id", name="uq_label_id_project_id"),
        Index(
            "ux_label_project_lower_name",
            "project_id",
            text("lower(name)"),
            unique=True,
        ),
        CheckConstraint(
            "color IN ('gray', 'red', 'orange', 'yellow', 'green', 'blue', 'purple', 'pink')",
            name="ck_label_color",
        ),
    )

    id: UUID = Field(default_factory=uuid.uuid7)
    project_id: UUID = Field(
        sa_column_args=(
            ForeignKey("project.id", ondelete="RESTRICT", name="fk_label_project_id"),
        ),
    )
    name: str
    color: str
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class WorkItem(SQLModel, table=True):
    """A unit of work. Never hard-deleted; deleted_at marks a soft delete."""

    __tablename__ = "work_item"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_work_item"),
        UniqueConstraint("id", "project_id", name="uq_work_item_id_project_id"),
        UniqueConstraint("project_id", "number", name="uq_work_item_project_number"),
        ForeignKeyConstraint(
            ["state_id", "project_id"],
            ["state.id", "state.project_id"],
            ondelete="RESTRICT",
            name="fk_work_item_state",
        ),
        ForeignKeyConstraint(
            ["parent_id", "project_id"],
            ["work_item.id", "work_item.project_id"],
            ondelete="RESTRICT",
            name="fk_work_item_parent",
        ),
        CheckConstraint("number > 0", name="ck_work_item_number_positive"),
        CheckConstraint(
            "priority IN ('none', 'low', 'medium', 'high', 'urgent')",
            name="ck_work_item_priority",
        ),
        CheckConstraint(
            "estimate IS NULL OR (estimate >= 0 AND estimate <= 999999.99)",
            name="ck_work_item_estimate_range",
        ),
        CheckConstraint("due_date >= start_date", name="ck_work_item_due_after_start"),
        CheckConstraint("parent_id <> id", name="ck_work_item_parent_not_self"),
        CheckConstraint(
            "(deleted_at IS NULL) = (deletion_id IS NULL)",
            name="ck_work_item_deletion_pair",
        ),
        Index("ix_work_item_assignee_id", "assignee_id"),
        Index("ix_work_item_parent_id", "parent_id"),
        Index("ix_work_item_state_id", "state_id"),
    )

    id: UUID = Field(default_factory=uuid.uuid7)
    project_id: UUID = Field(
        sa_column_args=(
            ForeignKey(
                "project.id", ondelete="RESTRICT", name="fk_work_item_project_id"
            ),
        ),
    )
    number: int
    title: str
    description: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    state_id: UUID
    priority: str = "none"
    assignee_id: UUID | None = Field(
        default=None,
        sa_column_args=(
            ForeignKey(
                "app_user.id", ondelete="RESTRICT", name="fk_work_item_assignee_id"
            ),
        ),
    )
    parent_id: UUID | None = None
    start_date: date | None = Field(default=None, sa_column=Column(Date, nullable=True))
    due_date: date | None = Field(default=None, sa_column=Column(Date, nullable=True))
    estimate: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(8, 2), nullable=True)
    )
    created_by_id: UUID = Field(
        sa_column_args=(
            ForeignKey(
                "app_user.id", ondelete="RESTRICT", name="fk_work_item_created_by_id"
            ),
        ),
    )
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    completed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    deleted_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    deletion_id: UUID | None = None


class WorkItemLabel(SQLModel, table=True):
    """Label attached to a work item. Deleting the label removes only these rows."""

    __tablename__ = "work_item_label"
    __table_args__ = (
        PrimaryKeyConstraint("work_item_id", "label_id", name="pk_work_item_label"),
        ForeignKeyConstraint(
            ["work_item_id", "project_id"],
            ["work_item.id", "work_item.project_id"],
            ondelete="RESTRICT",
            name="fk_work_item_label_work_item",
        ),
        ForeignKeyConstraint(
            ["label_id", "project_id"],
            ["label.id", "label.project_id"],
            ondelete="CASCADE",
            name="fk_work_item_label_label",
        ),
        Index("ix_work_item_label_label_id", "label_id"),
    )

    work_item_id: UUID
    label_id: UUID
    project_id: UUID


class WorkItemLink(SQLModel, table=True):
    """`blocks` (source blocks target) or `relates` (symmetric, source < target)."""

    __tablename__ = "work_item_link"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_work_item_link"),
        UniqueConstraint(
            "source_id",
            "target_id",
            "type",
            name="uq_work_item_link_source_target_type",
        ),
        ForeignKeyConstraint(
            ["source_id", "project_id"],
            ["work_item.id", "work_item.project_id"],
            ondelete="RESTRICT",
            name="fk_work_item_link_source",
        ),
        ForeignKeyConstraint(
            ["target_id", "project_id"],
            ["work_item.id", "work_item.project_id"],
            ondelete="RESTRICT",
            name="fk_work_item_link_target",
        ),
        CheckConstraint("type IN ('blocks', 'relates')", name="ck_work_item_link_type"),
        CheckConstraint("source_id <> target_id", name="ck_work_item_link_not_self"),
        CheckConstraint(
            "type <> 'relates' OR source_id < target_id",
            name="ck_work_item_link_relates_order",
        ),
        Index("ix_work_item_link_target_id", "target_id"),
    )

    id: UUID = Field(default_factory=uuid.uuid7)
    project_id: UUID
    source_id: UUID
    target_id: UUID
    type: str
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class Comment(SQLModel, table=True):
    """Markdown comment on a work item. Edits keep the row and set edited_at."""

    __tablename__ = "comment"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_comment"),
        Index("ix_comment_work_item_id_id", "work_item_id", "id"),
    )

    id: UUID = Field(default_factory=uuid.uuid7)
    work_item_id: UUID = Field(
        sa_column_args=(
            ForeignKey(
                "work_item.id", ondelete="RESTRICT", name="fk_comment_work_item_id"
            ),
        ),
    )
    author_id: UUID = Field(
        sa_column_args=(
            ForeignKey("app_user.id", ondelete="RESTRICT", name="fk_comment_author_id"),
        ),
    )
    body: str = Field(sa_column=Column(Text, nullable=False))
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    edited_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
