"""本人注册同意与受控恢复工单，不回填历史验证事实。"""

import sqlalchemy as sa

from alembic import op

revision = "b264c712b914"
down_revision = "51db6b2c73a8"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "registration_proofs",
        sa.Column("intent_hash", sa.String(64), primary_key=True),
        sa.Column("email_hash", sa.String(64), nullable=False),
        sa.Column("legal_version", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), unique=True),
        sa.Column("confirmed_at", sa.DateTime()),
    )
    op.create_index("ix_registration_proofs_expires_at", "registration_proofs", ["expires_at"])
    op.create_table(
        "recovery_requests",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("operation", sa.String(64), nullable=False, unique=True),
        sa.Column("owner", sa.String(64), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("email_hash", sa.String(64), nullable=False),
        sa.Column("credential_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used_at", sa.DateTime()),
    )
    op.create_index("ix_recovery_requests_user_id", "recovery_requests", ["user_id"])


def downgrade():
    connection = op.get_bind()
    for table in ("registration_proofs", "recovery_requests"):
        if connection.scalar(sa.select(1).select_from(sa.table(table)).limit(1)):
            raise RuntimeError("已有注册或恢复证据，请保留数据并向前修复。")
    op.drop_table("recovery_requests")
    op.drop_table("registration_proofs")
