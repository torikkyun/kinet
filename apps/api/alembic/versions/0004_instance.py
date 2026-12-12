"""instance settings, SMTP configuration, email templates

Revision ID: 0004_instance
Revises: 0003_workspace_access
Create Date: 2026-12-18

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_instance"
down_revision: Union[str, Sequence[str], None] = "0003_workspace_access"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The id = 1 check is what keeps each settings table to a single row.
    op.create_table(
        "instance_settings",
        # autoincrement=False: the singleton id is always 1 and must not get a
        # sequence that kinet_app cannot use.
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("timezone", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_instance_settings"),
        sa.CheckConstraint("id = 1", name="ck_instance_settings_singleton"),
    )

    op.create_table(
        "smtp_settings",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("host", sa.String(), nullable=False),
        sa.Column("port", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(), nullable=True),
        sa.Column("password_enc", sa.String(), nullable=True),
        sa.Column("from_address", sa.String(), nullable=False),
        sa.Column("from_name", sa.String(), nullable=False),
        sa.Column("use_tls", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_smtp_settings"),
        sa.CheckConstraint("id = 1", name="ck_smtp_settings_singleton"),
        sa.CheckConstraint(
            "port BETWEEN 1 AND 65535", name="ck_smtp_settings_port"
        ),
    )

    op.create_table(
        "email_template",
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("locale", sa.String(), nullable=False),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key", "locale", name="pk_email_template"),
        sa.CheckConstraint(
            "locale IN ('vi', 'en')", name="ck_email_template_locale"
        ),
    )

    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON TABLE "
        "instance_settings, smtp_settings, email_template TO kinet_app;"
    )


def downgrade() -> None:
    op.drop_table("email_template")
    op.drop_table("smtp_settings")
    op.drop_table("instance_settings")
