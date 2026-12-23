"""let kinet_app delete finished outbox jobs

Revision ID: 0005_outbox_cleanup
Revises: 0004_instance
Create Date: 2026-12-23

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0005_outbox_cleanup"
down_revision: Union[str, Sequence[str], None] = "0004_instance"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The worker deletes `done` jobs older than seven days. pending and failed
    # rows are never deleted by the worker, and audit_log stays append-only.
    op.execute("GRANT DELETE ON TABLE outbox TO kinet_app;")


def downgrade() -> None:
    op.execute("REVOKE DELETE ON TABLE outbox FROM kinet_app;")
