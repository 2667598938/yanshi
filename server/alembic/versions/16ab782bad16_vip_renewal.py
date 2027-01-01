"""Persist successful administrative renewal authorizations."""

import sqlalchemy as sa

from alembic import op

revision = "16ab782bad16"
down_revision = "4ec0fdf293ac"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "vip_renewal_receipts",
        sa.Column("request_id", sa.String(36), primary_key=True),
        sa.Column("actor_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("renewed_until", sa.DateTime(), nullable=False),
    )


def downgrade():
    connection = op.get_bind()
    # Keep the empty check and drop in one writer transaction.
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql("LOCK TABLE vip_renewal_receipts IN ACCESS EXCLUSIVE MODE")
    elif connection.dialect.name == "sqlite":
        connection.exec_driver_sql("UPDATE vip_renewal_receipts SET request_id=request_id WHERE 0")
    if connection.scalar(sa.text("SELECT 1 FROM vip_renewal_receipts LIMIT 1")):
        raise RuntimeError("拒绝降级：存在已提交的业务回执")
    op.drop_table("vip_renewal_receipts")
