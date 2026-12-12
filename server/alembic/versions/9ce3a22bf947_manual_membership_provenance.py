"""Keep the original manual membership term and any unresolved refund review."""

import sqlalchemy as sa

from alembic import op

revision = "9ce3a22bf947"
down_revision = "f8c47a13e021"
branch_labels = None
depends_on = None


def upgrade():
    # Existing aggregate expiry dates cannot identify what a particular order provided.
    op.add_column("users", sa.Column("manual_vip_fingerprint", sa.String(64), nullable=True))
    table = "commerce_manual_orders"
    op.add_column(table, sa.Column("membership_start", sa.DateTime(), nullable=True))
    op.add_column(table, sa.Column("membership_end", sa.DateTime(), nullable=True))
    op.add_column(table, sa.Column("membership_refund_review", sa.String(24), nullable=True))


def downgrade():
    db = op.get_bind()
    if db.execute(
        sa.text(
            "SELECT 1 FROM commerce_manual_orders WHERE membership_start IS NOT NULL "
            "OR membership_end IS NOT NULL OR membership_refund_review IS NOT NULL LIMIT 1"
        )
    ).first() or db.execute(
        sa.text("SELECT 1 FROM users WHERE manual_vip_fingerprint IS NOT NULL LIMIT 1")
    ).first():
        raise RuntimeError("Cannot discard manual membership grant or refund review evidence")
    for name in ("membership_refund_review", "membership_end", "membership_start"):
        op.drop_column("commerce_manual_orders", name)
    op.drop_column("users", "manual_vip_fingerprint")
