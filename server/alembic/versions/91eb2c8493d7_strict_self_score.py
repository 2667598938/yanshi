"""保存独立的封卷自评版本，不推算历史得分。"""

import sqlalchemy as sa

from alembic import op

revision = "91eb2c8493d7"
down_revision = "e20d61a0c594"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "strict_exam_scores",
        sa.Column("user_id", sa.Integer(), primary_key=True),
        sa.Column("attempt_id", sa.String(64), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("command_id", sa.String(64), nullable=False),
        sa.Column("signature", sa.String(64), nullable=False),
        sa.Column("receipt", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id", "attempt_id"],
            ["strict_exams.user_id", "strict_exams.attempt_id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("user_id", "command_id", name="uq_strict_score_command"),
    )


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM strict_exam_scores LIMIT 1")).first():
        raise RuntimeError("已有封卷自评记录，拒绝有损降级")
    op.drop_table("strict_exam_scores")
