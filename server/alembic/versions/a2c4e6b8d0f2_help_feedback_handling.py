"""help feedback handling

Revision ID: a2c4e6b8d0f2
Revises: f1d3b5c7e9a2
Create Date: 2026-12-09 11:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a2c4e6b8d0f2"
down_revision: str | None = "f1d3b5c7e9a2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("help_feedback", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("status", sa.String(length=12), server_default="open", nullable=False)
        )
        batch_op.add_column(
            sa.Column("admin_note", sa.String(length=500), server_default="", nullable=False)
        )
        batch_op.add_column(sa.Column("handled_by", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("handled_at", sa.DateTime(), nullable=True))
        batch_op.create_foreign_key("fk_help_feedback_handler", "users", ["handled_by"], ["id"])
        batch_op.create_check_constraint(
            "ck_help_feedback_status", "status IN ('open','handled','ignored')"
        )
        batch_op.create_index(batch_op.f("ix_help_feedback_status"), ["status"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("help_feedback", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_help_feedback_status"))
        batch_op.drop_constraint("ck_help_feedback_status", type_="check")
        batch_op.drop_constraint("fk_help_feedback_handler", type_="foreignkey")
        batch_op.drop_column("handled_at")
        batch_op.drop_column("handled_by")
        batch_op.drop_column("admin_note")
        batch_op.drop_column("status")
