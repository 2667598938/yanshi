"""Inactive fork run destinations, no backfill or wallet repricing."""

import sqlalchemy as sa

from alembic import op

revision = "e17a2c90bd63"
down_revision = "de12a9c07b31"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_history_fork_turns",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "run_id",
            sa.String(36),
            sa.ForeignKey("ai_wallet_runs.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "fork_id",
            sa.String(36),
            sa.ForeignKey("ai_history_forks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
    )
    op.create_index("ix_ai_history_fork_turns_fork_id", "ai_history_fork_turns", ["fork_id"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT COUNT(*) FROM ai_history_fork_turns")):
        raise RuntimeError("Fork turns exist: retain schema")
    op.drop_table("ai_history_fork_turns")
