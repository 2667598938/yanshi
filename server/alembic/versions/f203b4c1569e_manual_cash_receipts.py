"""Record confirmed manual receipts independently of fulfilled revenue."""

import sqlalchemy as sa

from alembic import op

revision = "f203b4c1569e"
down_revision = "4ec0fdf293ac"
branch_labels = None
depends_on = None


def upgrade():
    # A historical status alone cannot attest to a receipt or an external refund.
    op.create_table(
        "commerce_manual_cash_receipts",
        sa.Column(
            "order_id",
            sa.Integer(),
            sa.ForeignKey("commerce_manual_orders.id"),
            primary_key=True,
            autoincrement=False,
        ),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("confirmed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("payment_channel", sa.String(16), nullable=False),
        sa.Column("payment_reference", sa.String(80), nullable=False),
        sa.UniqueConstraint("payment_reference", name="uq_manual_receipt_payment"),
        sa.Column("refund_reference", sa.String(80)),
        sa.Column("refunded_at", sa.DateTime()),
        sa.Column("refunded_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("refund_note", sa.String(500)),
        sa.CheckConstraint("amount_cents > 0", name="ck_manual_receipt_positive"),
        sa.UniqueConstraint("refund_reference", name="uq_manual_receipt_refund"),
    )


def downgrade():
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql(
            "LOCK TABLE commerce_manual_cash_receipts IN ACCESS EXCLUSIVE MODE"
        )
    elif connection.dialect.name == "sqlite":
        connection.exec_driver_sql(
            "UPDATE commerce_manual_cash_receipts SET order_id=order_id WHERE 0"
        )
    if connection.scalar(sa.text("SELECT 1 FROM commerce_manual_cash_receipts LIMIT 1")):
        raise RuntimeError("已有人工收款凭证，拒绝降级")
    op.drop_table("commerce_manual_cash_receipts")
