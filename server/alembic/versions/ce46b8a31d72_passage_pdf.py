"""私有 PDF 的文件摘要与真实页码按版本保存，不推断旧文本页码。"""

import sqlalchemy as sa

from alembic import op

revision = "ce46b8a31d72"
down_revision = "91eb2c8493d7"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "study_passage_pdfs",
        sa.Column("user_id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.String(32), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("source_hash", sa.String(64), nullable=False),
        sa.Column("pages", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id", "key", "version"],
            ["study_passages.user_id", "study_passages.key", "study_passages.version"],
            ondelete="CASCADE",
        ),
    )


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM study_passage_pdfs LIMIT 1")).first():
        raise RuntimeError("已有 PDF 页码记录，拒绝有损降级")
    op.drop_table("study_passage_pdfs")
