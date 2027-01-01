"""Bind each authorized gift to one manual order."""

import sqlalchemy as sa

from alembic import op

revision = "ba873ad1cd25"
down_revision = "4ec0fdf293ac"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "commerce_gift_receipts",
        sa.Column("request_id", sa.String(36), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("order_no", sa.String(32), nullable=False, unique=True),
    )


def downgrade():
    connection = op.get_bind()
    # Keep the empty check and drop in one writer transaction.
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql("LOCK TABLE commerce_gift_receipts IN ACCESS EXCLUSIVE MODE")
    elif connection.dialect.name == "sqlite":
        connection.exec_driver_sql(
            "UPDATE commerce_gift_receipts SET request_id=request_id WHERE 0"
        )
    if connection.scalar(sa.text("SELECT 1 FROM commerce_gift_receipts LIMIT 1")):
        raise RuntimeError("拒绝降级：存在已提交的业务回执")
    op.drop_table("commerce_gift_receipts")
