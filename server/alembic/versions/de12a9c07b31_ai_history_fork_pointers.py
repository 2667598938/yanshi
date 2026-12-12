"""Candidate read-side fork pointers. No existing message or wallet run is rewritten."""

import sqlalchemy as sa

from alembic import op

revision = "de12a9c07b31"
down_revision = "c9d2e6ab0157"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_history_forks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.Integer(),
            sa.ForeignKey("ai_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "parent_id", sa.String(36), sa.ForeignKey("ai_history_forks.id", ondelete="CASCADE")
        ),
        sa.Column("pair_count", sa.Integer(), nullable=False),
        sa.CheckConstraint("pair_count BETWEEN 1 AND 4", name="ck_ai_fork_pairs"),
    )
    op.create_index("ix_ai_history_forks_conversation_id", "ai_history_forks", ["conversation_id"])
    op.create_table(
        "ai_history_fork_pairs",
        sa.Column(
            "fork_id",
            sa.String(36),
            sa.ForeignKey("ai_history_forks.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("position", sa.Integer(), primary_key=True),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("ai_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "answer_id",
            sa.Integer(),
            sa.ForeignKey("ai_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.CheckConstraint("position BETWEEN 0 AND 3", name="ck_ai_fork_position"),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT COUNT(*) FROM ai_history_forks")):
        raise RuntimeError("Fork pointers exist; retain schema and roll back application only")
    op.drop_table("ai_history_fork_pairs")
    op.drop_table("ai_history_forks")
