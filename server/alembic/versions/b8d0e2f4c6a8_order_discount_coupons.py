"""order discount coupons

Revision ID: b8d0e2f4c6a8
Revises: a7c9e1f3b5d7
Create Date: 2026-12-09 05:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b8d0e2f4c6a8"
down_revision: str | None = "a7c9e1f3b5d7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("marketing_coupons", schema=None) as batch_op:
        batch_op.drop_constraint("ck_marketing_coupon_status", type_="check")
        batch_op.add_column(sa.Column("locked_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("locked_until", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("locked_ref", sa.String(length=32), nullable=True))
        batch_op.create_check_constraint(
            "ck_marketing_coupon_status",
            "status IN ('active','locked','used','revoked','expired')",
        )
        batch_op.create_index(
            batch_op.f("ix_marketing_coupons_locked_ref"), ["locked_ref"], unique=False
        )

    with op.batch_alter_table("commerce_orders", schema=None) as batch_op:
        batch_op.add_column(sa.Column("coupon_id", sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column("coupon_code", sa.String(length=32), server_default="", nullable=False)
        )
        batch_op.add_column(
            sa.Column("discount_cents", sa.Integer(), server_default="0", nullable=False)
        )
        batch_op.create_foreign_key(
            "fk_commerce_order_coupon", "marketing_coupons", ["coupon_id"], ["id"]
        )
        batch_op.create_check_constraint("ck_commerce_order_discount", "discount_cents >= 0")

    with op.batch_alter_table("commerce_manual_orders", schema=None) as batch_op:
        batch_op.add_column(sa.Column("coupon_id", sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column("coupon_code", sa.String(length=32), server_default="", nullable=False)
        )
        batch_op.add_column(
            sa.Column("discount_cents", sa.Integer(), server_default="0", nullable=False)
        )
        batch_op.create_foreign_key(
            "fk_manual_order_coupon", "marketing_coupons", ["coupon_id"], ["id"]
        )
        batch_op.create_check_constraint("ck_commerce_manual_order_discount", "discount_cents >= 0")


def downgrade() -> None:
    with op.batch_alter_table("commerce_manual_orders", schema=None) as batch_op:
        batch_op.drop_constraint("ck_commerce_manual_order_discount", type_="check")
        batch_op.drop_constraint("fk_manual_order_coupon", type_="foreignkey")
        batch_op.drop_column("discount_cents")
        batch_op.drop_column("coupon_code")
        batch_op.drop_column("coupon_id")

    with op.batch_alter_table("commerce_orders", schema=None) as batch_op:
        batch_op.drop_constraint("ck_commerce_order_discount", type_="check")
        batch_op.drop_constraint("fk_commerce_order_coupon", type_="foreignkey")
        batch_op.drop_column("discount_cents")
        batch_op.drop_column("coupon_code")
        batch_op.drop_column("coupon_id")

    with op.batch_alter_table("marketing_coupons", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_marketing_coupons_locked_ref"))
        batch_op.drop_constraint("ck_marketing_coupon_status", type_="check")
        batch_op.drop_column("locked_ref")
        batch_op.drop_column("locked_until")
        batch_op.drop_column("locked_at")
        batch_op.create_check_constraint(
            "ck_marketing_coupon_status",
            "status IN ('active','used','revoked','expired')",
        )
