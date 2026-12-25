"""work items: states, labels, items, links, comments

Revision ID: 0006_work_items
Revises: 0005_outbox_cleanup
Create Date: 2026-12-25

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006_work_items"
down_revision: Union[str, Sequence[str], None] = "0005_outbox_cleanup"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "state",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_state"),
        sa.UniqueConstraint("id", "project_id", name="uq_state_id_project_id"),
        sa.CheckConstraint(
            "category IN ('backlog', 'unstarted', 'started', 'completed', 'canceled')",
            name="ck_state_category",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["project.id"],
            name="fk_state_project_id",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ux_state_project_lower_name",
        "state",
        ["project_id", sa.text("lower(name)")],
        unique=True,
    )

    op.create_table(
        "label",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("color", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_label"),
        sa.UniqueConstraint("id", "project_id", name="uq_label_id_project_id"),
        sa.CheckConstraint(
            "color IN ('gray', 'red', 'orange', 'yellow', 'green', 'blue', 'purple', 'pink')",
            name="ck_label_color",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["project.id"],
            name="fk_label_project_id",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ux_label_project_lower_name",
        "label",
        ["project_id", sa.text("lower(name)")],
        unique=True,
    )

    op.create_table(
        "work_item",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("state_id", sa.Uuid(), nullable=False),
        sa.Column("priority", sa.String(), nullable=False),
        sa.Column("assignee_id", sa.Uuid(), nullable=True),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("estimate", sa.Numeric(8, 2), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deletion_id", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_work_item"),
        sa.UniqueConstraint("id", "project_id", name="uq_work_item_id_project_id"),
        sa.UniqueConstraint("project_id", "number", name="uq_work_item_project_number"),
        sa.CheckConstraint("number > 0", name="ck_work_item_number_positive"),
        sa.CheckConstraint(
            "priority IN ('none', 'low', 'medium', 'high', 'urgent')",
            name="ck_work_item_priority",
        ),
        sa.CheckConstraint(
            "estimate IS NULL OR (estimate >= 0 AND estimate <= 999999.99)",
            name="ck_work_item_estimate_range",
        ),
        sa.CheckConstraint(
            "due_date >= start_date", name="ck_work_item_due_after_start"
        ),
        sa.CheckConstraint("parent_id <> id", name="ck_work_item_parent_not_self"),
        sa.CheckConstraint(
            "(deleted_at IS NULL) = (deletion_id IS NULL)",
            name="ck_work_item_deletion_pair",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["project.id"],
            name="fk_work_item_project_id",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["state_id", "project_id"],
            ["state.id", "state.project_id"],
            name="fk_work_item_state",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id", "project_id"],
            ["work_item.id", "work_item.project_id"],
            name="fk_work_item_parent",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["assignee_id"],
            ["app_user.id"],
            name="fk_work_item_assignee_id",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["app_user.id"],
            name="fk_work_item_created_by_id",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_work_item_assignee_id", "work_item", ["assignee_id"])
    op.create_index("ix_work_item_parent_id", "work_item", ["parent_id"])
    op.create_index("ix_work_item_state_id", "work_item", ["state_id"])

    op.create_table(
        "work_item_label",
        sa.Column("work_item_id", sa.Uuid(), nullable=False),
        sa.Column("label_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint(
            "work_item_id", "label_id", name="pk_work_item_label"
        ),
        sa.ForeignKeyConstraint(
            ["work_item_id", "project_id"],
            ["work_item.id", "work_item.project_id"],
            name="fk_work_item_label_work_item",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["label_id", "project_id"],
            ["label.id", "label.project_id"],
            name="fk_work_item_label_label",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_work_item_label_label_id", "work_item_label", ["label_id"]
    )

    op.create_table(
        "work_item_link",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_work_item_link"),
        sa.UniqueConstraint(
            "source_id",
            "target_id",
            "type",
            name="uq_work_item_link_source_target_type",
        ),
        sa.CheckConstraint(
            "type IN ('blocks', 'relates')", name="ck_work_item_link_type"
        ),
        sa.CheckConstraint("source_id <> target_id", name="ck_work_item_link_not_self"),
        sa.CheckConstraint(
            "type <> 'relates' OR source_id < target_id",
            name="ck_work_item_link_relates_order",
        ),
        sa.ForeignKeyConstraint(
            ["source_id", "project_id"],
            ["work_item.id", "work_item.project_id"],
            name="fk_work_item_link_source",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["target_id", "project_id"],
            ["work_item.id", "work_item.project_id"],
            name="fk_work_item_link_target",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_work_item_link_target_id", "work_item_link", ["target_id"])

    op.create_table(
        "comment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("work_item_id", sa.Uuid(), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_comment"),
        sa.ForeignKeyConstraint(
            ["work_item_id"],
            ["work_item.id"],
            name="fk_comment_work_item_id",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["app_user.id"],
            name="fk_comment_author_id",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_comment_work_item_id_id", "comment", ["work_item_id", "id"]
    )

    # Work items are never hard-deleted (spec 12): no DELETE on work_item.
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON TABLE "
        "state, label, work_item, work_item_label, work_item_link, comment "
        "TO kinet_app;"
    )
    op.execute(
        "GRANT DELETE ON TABLE "
        "state, label, work_item_label, work_item_link, comment TO kinet_app;"
    )


def downgrade() -> None:
    op.drop_table("comment")
    op.drop_table("work_item_link")
    op.drop_table("work_item_label")
    op.drop_table("work_item")
    op.drop_table("label")
    op.drop_table("state")
