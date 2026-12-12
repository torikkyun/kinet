"""workspaces, projects, roles, grants, memberships, invitations

Revision ID: 0003_workspace_access
Revises: 0002_identity
Create Date: 2026-12-18

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_workspace_access"
down_revision: Union[str, Sequence[str], None] = "0002_identity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "workspace",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_workspace"),
        sa.UniqueConstraint("slug", name="uq_workspace_slug"),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9-]{2,40}$'", name="ck_workspace_slug_format"
        ),
    )

    op.create_table(
        "project",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_project"),
        sa.UniqueConstraint("workspace_id", "key", name="uq_project_workspace_key"),
        sa.UniqueConstraint("id", "workspace_id", name="uq_project_id_workspace_id"),
        sa.CheckConstraint(
            "key ~ '^[A-Z][A-Z0-9]{1,9}$'", name="ck_project_key_format"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspace.id"],
            name="fk_project_workspace_id",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_project_workspace_id", "project", ["workspace_id"])

    op.create_table(
        "role",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_role"),
        sa.UniqueConstraint("id", "workspace_id", name="uq_role_id_workspace_id"),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspace.id"],
            name="fk_role_workspace_id",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ux_role_workspace_lower_name",
        "role",
        ["workspace_id", sa.text("lower(name)")],
        unique=True,
    )

    op.create_table(
        "permission_catalog",
        sa.Column("resource", sa.String(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("scopes", postgresql.JSONB(), nullable=False),
        sa.Column("has_field_groups", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("resource", "action", name="pk_permission_catalog"),
        sa.CheckConstraint(
            "jsonb_typeof(scopes) = 'array'",
            name="ck_permission_catalog_scopes",
        ),
    )

    op.create_table(
        "role_grant",
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("resource", sa.String(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("scope", sa.String(), nullable=False),
        sa.Column("field_groups", postgresql.JSONB(), nullable=False),
        sa.PrimaryKeyConstraint(
            "role_id", "resource", "action", name="pk_role_grant"
        ),
        sa.ForeignKeyConstraint(
            ["resource", "action"],
            ["permission_catalog.resource", "permission_catalog.action"],
            name="fk_role_grant_catalog",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["role.id"],
            name="fk_role_grant_role",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "scope IN ('all', 'own', 'assigned')", name="ck_role_grant_scope"
        ),
        sa.CheckConstraint(
            "scope = 'all' "
            "OR (resource IN ('work_item', 'comment') "
            "AND action IN ('read', 'update', 'delete'))",
            name="ck_role_grant_scope_allowed",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(field_groups) = 'array'",
            name="ck_role_grant_field_groups",
        ),
        sa.CheckConstraint(
            "field_groups = '[]'::jsonb "
            "OR (resource = 'work_item' AND action = 'update')",
            name="ck_role_grant_field_groups_allowed",
        ),
    )

    op.create_table(
        "workspace_membership",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint(
            "user_id", "workspace_id", name="pk_workspace_membership"
        ),
        sa.ForeignKeyConstraint(
            ["role_id", "workspace_id"],
            ["role.id", "role.workspace_id"],
            name="fk_workspace_membership_role",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app_user.id"],
            name="fk_workspace_membership_user_id",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspace.id"],
            name="fk_workspace_membership_workspace_id",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_workspace_membership_workspace_id",
        "workspace_membership",
        ["workspace_id"],
    )
    op.create_index(
        "ix_workspace_membership_role_id", "workspace_membership", ["role_id"]
    )

    op.create_table(
        "project_membership",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint(
            "user_id", "project_id", name="pk_project_membership"
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "workspace_id"],
            [
                "workspace_membership.user_id",
                "workspace_membership.workspace_id",
            ],
            name="fk_project_membership_membership",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "workspace_id"],
            ["project.id", "project.workspace_id"],
            name="fk_project_membership_project",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_id", "workspace_id"],
            ["role.id", "role.workspace_id"],
            name="fk_project_membership_role",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_project_membership_project_id", "project_membership", ["project_id"]
    )
    op.create_index(
        "ix_project_membership_role_id", "project_membership", ["role_id"]
    )

    op.create_table(
        "invitation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("invited_by_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(), nullable=True),
        sa.Column("locale", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "workspace_id", name="pk_invitation"),
        sa.UniqueConstraint("id", name="uq_invitation_id"),
        sa.UniqueConstraint("token_hash", name="uq_invitation_token_hash"),
        sa.ForeignKeyConstraint(
            ["user_id", "workspace_id"],
            [
                "workspace_membership.user_id",
                "workspace_membership.workspace_id",
            ],
            name="fk_invitation_membership",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_id"],
            ["app_user.id"],
            name="fk_invitation_invited_by",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "locale IN ('vi', 'en')", name="ck_invitation_locale"
        ),
    )
    op.create_index("ix_invitation_workspace_id", "invitation", ["workspace_id"])

    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON TABLE "
        "workspace, project, role, permission_catalog, role_grant, "
        "workspace_membership, project_membership, invitation TO kinet_app;"
    )
    # Users, workspaces and projects are never hard-deleted (spec 12).
    op.execute(
        "GRANT DELETE ON TABLE "
        "role, role_grant, workspace_membership, project_membership, invitation "
        "TO kinet_app;"
    )


def downgrade() -> None:
    op.drop_index("ix_invitation_workspace_id", table_name="invitation")
    op.drop_table("invitation")
    op.drop_index("ix_project_membership_role_id", table_name="project_membership")
    op.drop_index("ix_project_membership_project_id", table_name="project_membership")
    op.drop_table("project_membership")
    op.drop_index(
        "ix_workspace_membership_role_id", table_name="workspace_membership"
    )
    op.drop_index(
        "ix_workspace_membership_workspace_id", table_name="workspace_membership"
    )
    op.drop_table("workspace_membership")
    op.drop_table("role_grant")
    op.drop_table("permission_catalog")
    op.drop_index("ux_role_workspace_lower_name", table_name="role")
    op.drop_table("role")
    op.drop_index("ix_project_workspace_id", table_name="project")
    op.drop_table("project")
    op.drop_table("workspace")
