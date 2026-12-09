"""support auto assignment, low-score follow-up and workload fields

Revision ID: d2e3f4a5b6c7
Revises: c1d2e3f4a5b6
Create Date: 2026-12-09 19:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d2e3f4a5b6c7"
down_revision: str | None = "c1d2e3f4a5b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("support_tickets", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "assignment_source", sa.String(length=16), server_default="manual", nullable=False
            )
        )
        batch_op.add_column(
            sa.Column(
                "follow_up_status", sa.String(length=12), server_default="none", nullable=False
            )
        )
        batch_op.add_column(
            sa.Column("follow_up_note", sa.String(length=500), server_default="", nullable=False)
        )
        batch_op.add_column(sa.Column("followed_up_by", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("followed_up_at", sa.DateTime(), nullable=True))
        batch_op.create_index(
            batch_op.f("ix_support_tickets_follow_up_status"), ["follow_up_status"], unique=False
        )
        batch_op.create_check_constraint(
            "ck_support_ticket_follow_up", "follow_up_status IN ('none', 'pending', 'done')"
        )
        batch_op.create_check_constraint(
            "ck_support_ticket_assignment_source",
            "assignment_source IN ('manual', 'auto', 'reply')",
        )
        batch_op.create_foreign_key(
            "fk_support_tickets_followed_up_by_users",
            "users",
            ["followed_up_by"],
            ["id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("support_tickets", schema=None) as batch_op:
        batch_op.drop_constraint("fk_support_tickets_followed_up_by_users", type_="foreignkey")
        batch_op.drop_constraint("ck_support_ticket_assignment_source", type_="check")
        batch_op.drop_constraint("ck_support_ticket_follow_up", type_="check")
        batch_op.drop_index(batch_op.f("ix_support_tickets_follow_up_status"))
        batch_op.drop_column("followed_up_at")
        batch_op.drop_column("followed_up_by")
        batch_op.drop_column("follow_up_note")
        batch_op.drop_column("follow_up_status")
        batch_op.drop_column("assignment_source")
