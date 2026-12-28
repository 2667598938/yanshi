"""Retire connections without losing billing references and retain directory hints."""

import sqlalchemy as sa

from alembic import op

revision = "3a2411b8df2c"
down_revision = "62cd8e4af091"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("ai_platform_connections", sa.Column("deleted_at", sa.DateTime()))
    op.add_column(
        "ai_platform_models",
        sa.Column("reported_capabilities", sa.JSON(), nullable=False, server_default="[]"),
    )


def downgrade():
    # Never bring back an erased credential. Old code sees a disabled connection.
    op.drop_column("ai_platform_models", "reported_capabilities")
    op.drop_column("ai_platform_connections", "deleted_at")
