"""site theme versions

Revision ID: a7c9e1f3b5d7
Revises: f6a8b0c2d4e6
Create Date: 2026-12-09 03:20:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a7c9e1f3b5d7"
down_revision: str | None = "f6a8b0c2d4e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "site_theme_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="draft", nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "status IN ('draft','published','archived')", name="ck_site_theme_status"
        ),
        sa.CheckConstraint("version >= 1", name="ck_site_theme_version_positive"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version", name="uq_site_theme_version"),
    )
    op.create_index(
        "uq_site_theme_one_published",
        "site_theme_versions",
        ["status"],
        unique=True,
        sqlite_where=sa.text("status = 'published'"),
        postgresql_where=sa.text("status = 'published'"),
    )
    with op.batch_alter_table("site_theme_versions", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_site_theme_versions_status"), ["status"], unique=False)


def downgrade() -> None:
    op.drop_index("uq_site_theme_one_published", table_name="site_theme_versions")
    with op.batch_alter_table("site_theme_versions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_site_theme_versions_status"))
    op.drop_table("site_theme_versions")
