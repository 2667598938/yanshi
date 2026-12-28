"""私有文本版本、标注与挖空历史。既有卡按需保留第一版。"""

import sqlalchemy as sa

from alembic import op

revision = "b085f1fc2c41"
down_revision = "39db2cab1385"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "study_passages",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("key", sa.String(32), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
    )
    op.create_table(
        "study_passage_marks",
        sa.Column("user_id", sa.Integer(), primary_key=True),
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("key", sa.String(32), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id", "key", "version"],
            ["study_passages.user_id", "study_passages.key", "study_passages.version"],
            ondelete="CASCADE",
        ),
    )
    op.create_table(
        "v3_cloze_versions",
        sa.Column(
            "card_id",
            sa.Integer(),
            sa.ForeignKey("v3_cloze_cards.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
    )


def downgrade():
    for table in ("study_passages", "v3_cloze_versions"):
        if op.get_bind().execute(sa.text(f"SELECT 1 FROM {table} LIMIT 1")).first():
            raise RuntimeError("已有私人资料或卡片版本，拒绝有损降级")
    for table in ("v3_cloze_versions", "study_passage_marks", "study_passages"):
        op.drop_table(table)
