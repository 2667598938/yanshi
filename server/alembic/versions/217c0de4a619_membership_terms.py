"""保留订单会员期来源。不推断历史期限。"""

import sqlalchemy as sa

from alembic import op

revision = "217c0de4a619"
down_revision = "b264c712b914"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "membership_terms",
        sa.Column("source", sa.String(12), primary_key=True),
        sa.Column("order_no", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=False),
        sa.Column("reversed_at", sa.DateTime()),
        sa.Column("superseded_at", sa.DateTime()),
        sa.CheckConstraint("ends_at > starts_at", name="ck_membership_term_dates"),
    )
    op.create_index("ix_membership_terms_user_id", "membership_terms", ["user_id"])


def downgrade():
    if op.get_bind().execute(sa.text("select 1 from membership_terms limit 1")).first():
        raise RuntimeError("已有会员履约期记录，拒绝有损降级")
    op.drop_table("membership_terms")
