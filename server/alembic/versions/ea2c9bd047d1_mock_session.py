"""Allow one score per owner's recorded mock without rewriting manual scores."""

import sqlalchemy as sa

from alembic import op

revision = "ea2c9bd047d1"
down_revision = "d14e9c238af6"
branch_labels = None
depends_on = None

TABLE = "v3_paper_scores"
INDEX = "uq_v3_paper_mock_session"


def upgrade():
    op.add_column(TABLE, sa.Column("mock_session_id", sa.String(500)))
    op.create_index(INDEX, TABLE, ["user_id", "mock_session_id"], unique=True)


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT 1 FROM v3_paper_scores WHERE mock_session_id IS NOT NULL LIMIT 1")
    ):
        raise RuntimeError("Mock link exists: retain schema and restore a verified backup")
    op.drop_index(INDEX, table_name=TABLE)
    op.drop_column(TABLE, "mock_session_id")
