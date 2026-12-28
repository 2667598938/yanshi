"""Allow purchased credits to have no deadline. Keep all historical dates."""

import sqlalchemy as sa

from alembic import op

revision = "b31a4d8e76c2"
down_revision = "260d67ce1f81"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("ai_wallet_buckets") as batch:
        batch.alter_column("expires_at", existing_type=sa.DateTime(), nullable=True)
        batch.create_check_constraint(
            "ck_ai_wallet_bucket_expiry",
            "expires_at IS NOT NULL OR (scope = 'general' AND "
            "(grant_key LIKE 'commerce:%' OR grant_key LIKE 'manual:%'))",
        )


def downgrade():
    conn = op.get_bind()
    if conn.execute(
        sa.text("SELECT 1 FROM ai_wallet_buckets WHERE expires_at IS NULL LIMIT 1")
    ).first():
        raise RuntimeError("已有无固定到期的购买额度，不能直接降级")
    # Old code would silently grant 365 days on an outstanding order. Match
    # explicit JSON null only, not historical snapshots without this field.
    is_null = (
        "json_type(product_snapshot, '$.token_valid_days') = 'null'"
        if conn.dialect.name == "sqlite"
        else "json_typeof(product_snapshot -> 'token_valid_days') = 'null'"
    )
    for table in ("commerce_orders", "commerce_manual_orders"):
        if conn.execute(sa.text(f"SELECT 1 FROM {table} WHERE {is_null} LIMIT 1")).first():
            raise RuntimeError("已有无固定到期的购买订单，不能直接降级")
    with op.batch_alter_table("ai_wallet_buckets") as batch:
        batch.drop_constraint("ck_ai_wallet_bucket_expiry", type_="check")
        batch.alter_column("expires_at", existing_type=sa.DateTime(), nullable=False)
