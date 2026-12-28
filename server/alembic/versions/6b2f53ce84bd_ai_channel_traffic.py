"""Persist cross-worker provider admission state and limits."""

import sqlalchemy as sa

from alembic import op

revision = "6b2f53ce84bd"
down_revision = "3a2411b8df2c"
branch_labels = None
depends_on = None


def upgrade():
    for column in ("traffic_policy", "traffic_state"):
        op.add_column(
            "ai_platform_connections",
            sa.Column(column, sa.JSON(), nullable=False, server_default="{}"),
        )


def downgrade():
    op.drop_column("ai_platform_connections", "traffic_state")
    op.drop_column("ai_platform_connections", "traffic_policy")
