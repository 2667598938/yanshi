"""Make a retried manual VIP adjustment a single operation."""

import sqlalchemy as sa

from alembic import op

revision = "ab56cf0a8d23"
down_revision = "f9a2c807d145"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "vip_adjustment_receipts",
        sa.Column("operation", sa.String(64), primary_key=True),
        sa.Column("signature", sa.String(64), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT 1 FROM vip_adjustment_receipts LIMIT 1")):
        raise RuntimeError("已有会员调整回执，降级会失去重试保护。请保留回执并向前修复。")
    op.drop_table("vip_adjustment_receipts")
