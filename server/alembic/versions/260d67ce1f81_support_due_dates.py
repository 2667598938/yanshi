"""Snapshot service targets on new tickets without altering past promises."""

import sqlalchemy as sa

from alembic import op

revision = "260d67ce1f81"
down_revision = "76d2a0e487ab"
branch_labels = None
depends_on = None
FIELDS = ("first_due", "first_reminder", "resolution_due", "resolution_reminder")


def upgrade():
    for name in FIELDS:
        op.add_column("support_tickets", sa.Column(name, sa.DateTime()))


def downgrade():
    if (
        op.get_bind()
        .execute(sa.text("SELECT 1 FROM support_tickets WHERE first_due IS NOT NULL LIMIT 1"))
        .first()
    ):
        raise RuntimeError("需保留已约定的工单时限，不能直接降级")
    for name in FIELDS:
        op.drop_column("support_tickets", name)
