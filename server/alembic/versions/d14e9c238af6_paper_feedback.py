"""Keep unreported exam scales and feedback unknown on existing attempts."""

import sqlalchemy as sa

from alembic import op

revision = "d14e9c238af6"
down_revision = "adc0e2b6d419"
branch_labels = None
depends_on = None

TABLE = "v3_paper_scores"


def upgrade():
    op.add_column(TABLE, sa.Column("total_score", sa.Integer()))
    op.add_column(TABLE, sa.Column("elapsed_min", sa.Integer()))
    op.add_column(TABLE, sa.Column("weak_point", sa.String(100)))
    op.add_column(TABLE, sa.Column("error_reason", sa.String(16)))


def downgrade():
    if op.get_bind().scalar(
        sa.text(
            "SELECT 1 FROM v3_paper_scores WHERE total_score IS NOT NULL "
            "OR elapsed_min IS NOT NULL OR weak_point IS NOT NULL OR error_reason IS NOT NULL "
            "LIMIT 1"
        )
    ):
        raise RuntimeError("Paper feedback exists: retain schema and restore a verified backup")
    for column in ("error_reason", "weak_point", "elapsed_min", "total_score"):
        op.drop_column(TABLE, column)
