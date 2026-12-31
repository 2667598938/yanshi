"""Keep the original membership term separate from later purchases."""

import sqlalchemy as sa

from alembic import op

revision = "9be184d6cf21"
down_revision = "4ec0fdf293ac"
branch_labels = None
depends_on = None


def upgrade():
    # A current user deadline cannot establish the origin of a historical term.
    op.add_column("users", sa.Column("vip_source_order_no", sa.String(32)))
    op.add_column("commerce_orders", sa.Column("membership_granted_until", sa.DateTime()))
    op.add_column(
        "commerce_refunds",
        sa.Column(
            "membership_review_required", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )


def downgrade():
    db = op.get_bind()
    if db.dialect.name == "postgresql":
        db.exec_driver_sql(
            "LOCK TABLE commerce_refunds, commerce_orders, users IN ACCESS EXCLUSIVE MODE"
        )
    elif db.dialect.name == "sqlite":
        db.exec_driver_sql("UPDATE commerce_orders SET id = id WHERE 0")
    checks = (
        "SELECT 1 FROM users WHERE vip_source_order_no IS NOT NULL LIMIT 1",
        "SELECT 1 FROM commerce_orders WHERE membership_granted_until IS NOT NULL LIMIT 1",
        "SELECT 1 FROM commerce_refunds WHERE membership_review_required LIMIT 1",
    )
    if any(db.scalar(sa.text(query)) for query in checks):
        raise RuntimeError("拒绝降级：已有会员发放凭证或退款待核记录")
    op.drop_column("commerce_refunds", "membership_review_required")
    op.drop_column("commerce_orders", "membership_granted_until")
    op.drop_column("users", "vip_source_order_no")
