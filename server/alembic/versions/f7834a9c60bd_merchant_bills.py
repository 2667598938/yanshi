"""Separate imported merchant bills from signed queries."""

import sqlalchemy as sa

from alembic import op

revision = "f7834a9c60bd"
down_revision = "4381ada7147e"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "commerce_bills",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False, unique=True),
        sa.Column("provider", sa.String(16), nullable=False),
        sa.Column("day", sa.String(10), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
    )
    op.create_index("ix_commerce_bills_day", "commerce_bills", ["day"])
    with op.batch_alter_table("commerce_checks") as batch:
        batch.add_column(sa.Column("bill_id", sa.Integer()))
        batch.create_foreign_key("fk_check_bill", "commerce_bills", ["bill_id"], ["id"])
        batch.create_index("ix_commerce_checks_bill_id", ["bill_id"])


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM commerce_bills LIMIT 1")).first():
        raise RuntimeError("保留商户账单及复核证据，禁止直接降级")
    with op.batch_alter_table("commerce_checks") as batch:
        batch.drop_index("ix_commerce_checks_bill_id")
        batch.drop_constraint("fk_check_bill", type_="foreignkey")
        batch.drop_column("bill_id")
    op.drop_table("commerce_bills")
