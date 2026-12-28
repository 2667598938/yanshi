"""卡片版本下的逐空练习、固定周期快照及一次性正式结算。"""

import sqlalchemy as sa

from alembic import op

revision = "e20d61a0c594"
down_revision = "d2c149ea825f"
branch_labels = None
depends_on = None


def version_fk():
    return sa.ForeignKeyConstraint(
        ["card_id", "version"],
        ["v3_cloze_versions.card_id", "v3_cloze_versions.version"],
        ondelete="CASCADE",
    )


def upgrade():
    op.create_table(
        "v3_cloze_cycles",
        sa.Column("card_id", sa.Integer(), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("occurrence", sa.String(32)),
        sa.Column("state", sa.Text(), nullable=False),
        version_fk(),
    )
    op.create_table(
        "v3_cloze_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("card_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("command_id", sa.String(64), nullable=False),
        sa.Column("occurrence", sa.String(32)),
        sa.Column("signature", sa.String(64), nullable=False),
        sa.Column("receipt", sa.Text(), nullable=False),
        version_fk(),
        sa.UniqueConstraint("user_id", "command_id", name="uq_cloze_command"),
        sa.UniqueConstraint("occurrence", name="uq_cloze_settlement"),
    )
    op.create_index("ix_cloze_attempt_history", "v3_cloze_attempts", ["card_id", "version", "id"])


def downgrade():
    for table in ("v3_cloze_cycles", "v3_cloze_attempts"):
        if op.get_bind().execute(sa.text(f"SELECT 1 FROM {table} LIMIT 1")).first():
            raise RuntimeError("已有卡片复习或作答证据，拒绝有损降级")
    op.drop_table("v3_cloze_attempts")
    op.drop_table("v3_cloze_cycles")
