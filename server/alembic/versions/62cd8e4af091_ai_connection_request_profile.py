"""Add administrator-selected protocol compatibility for AI provider connections."""

import sqlalchemy as sa

from alembic import op

revision = "62cd8e4af091"
down_revision = "51db6b2c73a8"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "ai_platform_connections",
        sa.Column("request_profile", sa.String(40), server_default="standard", nullable=False),
    )


def downgrade():
    op.drop_column("ai_platform_connections", "request_profile")
