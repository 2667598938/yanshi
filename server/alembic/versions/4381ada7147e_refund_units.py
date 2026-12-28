"""Bind approved reversal units to the original refund, retain unknown holds."""

import sqlalchemy as sa

from alembic import op

revision = "4381ada7147e"
down_revision = "b9211e40e8ac"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("commerce_refunds", sa.Column("benefit_units", sa.BigInteger()))
    op.add_column(
        "commerce_refunds",
        sa.Column("held_units", sa.BigInteger(), nullable=False, server_default="0"),
    )


def downgrade():
    if op.get_bind().scalar(
        sa.text(
            "SELECT COUNT(*) FROM commerce_refunds WHERE held_units <> 0 OR (benefit_units IS NOT NULL AND status IN ('requested','processing','approved','failed'))"
        )
    ):
        raise RuntimeError("仍有待处理退款，须保留权益确认和冻结记录")
    op.drop_column("commerce_refunds", "held_units")
    op.drop_column("commerce_refunds", "benefit_units")
