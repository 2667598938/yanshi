"""多实例高权限配置版本。零版沿用原配置，仅显式增加版本才启用。"""

import sqlalchemy as sa

from alembic import op

revision = "d2c149ea825f"
down_revision = "c8d2e31f9a06"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "privileged_policy",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
    )


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM privileged_policy LIMIT 1")).first():
        raise RuntimeError("已启用高权限配置版本，拒绝撤销跨实例保护")
    op.drop_table("privileged_policy")
