"""Keep separate execution, transport-delivery and billing facts for admitted runs."""
import sqlalchemy as sa

from alembic import op

revision = "f8c47a13e021"
down_revision = "e40b76fd213a"
branch_labels = None
depends_on = None


def upgrade():
    # SQL NULL is deliberately unspecified, including all pre-migration rows.
    op.add_column("ai_wallet_runs", sa.Column("stream_outcome", sa.JSON(), nullable=True))


def downgrade():
    conn = op.get_bind()
    if conn.execute(
        sa.text("SELECT 1 FROM ai_wallet_runs WHERE stream_outcome IS NOT NULL LIMIT 1")
    ).first():
        raise RuntimeError("Cannot discard recorded wallet stream outcomes")
    op.drop_column("ai_wallet_runs", "stream_outcome")
