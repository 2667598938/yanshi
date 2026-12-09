"""support ticket rating

Revision ID: f1d3b5c7e9a2
Revises: e9c1f3b5d7a9
Create Date: 2026-12-09 09:20:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f1d3b5c7e9a2"
down_revision: str | None = "e9c1f3b5d7a9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("support_tickets", schema=None) as batch_op:
        batch_op.add_column(sa.Column("rating", sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column("rating_comment", sa.String(length=500), server_default="", nullable=False)
        )
        batch_op.add_column(sa.Column("rated_at", sa.DateTime(), nullable=True))
        batch_op.create_check_constraint(
            "ck_support_ticket_rating", "rating IS NULL OR (rating >= 1 AND rating <= 5)"
        )


def downgrade() -> None:
    with op.batch_alter_table("support_tickets", schema=None) as batch_op:
        batch_op.drop_constraint("ck_support_ticket_rating", type_="check")
        batch_op.drop_column("rated_at")
        batch_op.drop_column("rating_comment")
        batch_op.drop_column("rating")
