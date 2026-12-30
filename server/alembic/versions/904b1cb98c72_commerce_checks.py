"""Persist read-only reconciliation and exception handling."""

import sqlalchemy as sa

from alembic import op

revision = "904b1cb98c72"
down_revision = "051e0f7d3c86"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "commerce_checks",
        sa.Column("subject", sa.String(40), primary_key=True),
        sa.Column("day", sa.String(10), nullable=False),
        sa.Column("provider", sa.String(16), nullable=False),
        sa.Column("order_no", sa.String(32), nullable=False),
        sa.Column("refund_no", sa.String(32), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("snapshot", sa.JSON, nullable=False),
        sa.Column("lease", sa.String(32)),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
        sa.Column("reviewer_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("note", sa.String(300)),
        sa.Column("reviewed_at", sa.DateTime()),
    )
    op.create_index("ix_commerce_checks_day", "commerce_checks", ["day"])


def downgrade():
    op.drop_table("commerce_checks")
