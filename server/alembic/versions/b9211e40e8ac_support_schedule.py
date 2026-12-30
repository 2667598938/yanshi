"""Planned support shifts and SLA alerts."""

import sqlalchemy as sa

from alembic import op

revision = "b9211e40e8ac"
down_revision = "904b1cb98c72"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "support_schedules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("admin_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("cancelled_at", sa.DateTime()),
        sa.CheckConstraint("ends_at > starts_at", name="ck_support_schedule_time"),
    )
    op.create_index(
        "ix_support_schedule_window", "support_schedules", ["admin_id", "starts_at", "ends_at"]
    )
    op.create_table(
        "support_alerts",
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("support_tickets.id"), primary_key=True),
        sa.Column("phase", sa.String(24), primary_key=True),
        sa.Column("sent_at", sa.DateTime(), nullable=False),
        sa.Column("recipients", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("support_alerts")
    op.drop_table("support_schedules")
