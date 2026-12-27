"""严格纸笔场次独立于普通练习和自报分数。"""

import sqlalchemy as sa

from alembic import op

revision = "39db2cab1385"
down_revision = "217c0de4a619"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "strict_exams",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("attempt_id", sa.String(64), primary_key=True),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("subject", sa.String(100), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("deadline", sa.DateTime(), nullable=False),
        sa.Column("sealed_at", sa.DateTime()),
        sa.Column("writer", sa.String(64), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("receipts", sa.Text(), nullable=False),
    )


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM strict_exams LIMIT 1")).first():
        raise RuntimeError("已有严格模考记录，拒绝有损降级")
    op.drop_table("strict_exams")
