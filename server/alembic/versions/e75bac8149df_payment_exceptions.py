"""Keep verified excess receipts under the existing unique channel trade key."""

import sqlalchemy as sa

from alembic import op

revision = "e75bac8149df"
down_revision = "b31a4d8e76c2"
branch_labels = None
depends_on = None

_NORMAL = "'created', 'pending', 'paid', 'failed', 'closed', 'refunded'"
_EXCEPTIONS = "'duplicate_paid', 'paid_after_close'"


def _replace_status(values):
    with op.batch_alter_table("commerce_payments") as batch:
        batch.drop_constraint("ck_commerce_payment_status", type_="check")
        batch.create_check_constraint("ck_commerce_payment_status", f"status IN ({values})")


def upgrade():
    _replace_status(f"{_NORMAL}, {_EXCEPTIONS}")


def downgrade():
    if (
        op.get_bind()
        .execute(
            sa.text(f"SELECT 1 FROM commerce_payments WHERE status IN ({_EXCEPTIONS}) LIMIT 1")
        )
        .first()
    ):
        raise RuntimeError("存在异常到账流水，不能降级丢失核对证据")
    _replace_status(_NORMAL)
