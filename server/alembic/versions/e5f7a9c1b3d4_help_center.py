"""help center categories, articles and feedback

Revision ID: e5f7a9c1b3d4
Revises: d4e6f8a0b2c3
Create Date: 2026-12-09 01:20:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e5f7a9c1b3d4"
down_revision: Union[str, None] = "d4e6f8a0b2c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "help_categories",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("slug", sa.String(length=48), nullable=False),
        sa.Column("icon", sa.String(length=32), server_default="", nullable=False),
        sa.Column("description", sa.String(length=200), server_default="", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("enabled", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_help_category_slug"),
    )
    with op.batch_alter_table("help_categories", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_help_categories_slug"), ["slug"], unique=False)

    op.create_table(
        "help_articles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.String(length=240), server_default="", nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=12), server_default="draft", nullable=False),
        sa.Column("featured", sa.Integer(), server_default="0", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("views", sa.Integer(), server_default="0", nullable=False),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("status IN ('draft','published')", name="ck_help_article_status"),
        sa.CheckConstraint("views >= 0", name="ck_help_article_views"),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["help_categories.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_help_article_slug"),
    )
    with op.batch_alter_table("help_articles", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_help_articles_category_id"), ["category_id"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_help_articles_slug"), ["slug"], unique=False)
        batch_op.create_index(batch_op.f("ix_help_articles_status"), ["status"], unique=False)

    op.create_table(
        "help_feedback",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("article_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("helpful", sa.Integer(), nullable=False),
        sa.Column("comment", sa.String(length=500), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("helpful IN (0,1)", name="ck_help_feedback_helpful"),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["help_articles.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("article_id", "user_id", name="uq_help_feedback_article_user"),
    )
    with op.batch_alter_table("help_feedback", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_help_feedback_article_id"), ["article_id"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_help_feedback_user_id"), ["user_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("help_feedback", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_help_feedback_user_id"))
        batch_op.drop_index(batch_op.f("ix_help_feedback_article_id"))
    op.drop_table("help_feedback")
    with op.batch_alter_table("help_articles", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_help_articles_status"))
        batch_op.drop_index(batch_op.f("ix_help_articles_slug"))
        batch_op.drop_index(batch_op.f("ix_help_articles_category_id"))
    op.drop_table("help_articles")
    with op.batch_alter_table("help_categories", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_help_categories_slug"))
    op.drop_table("help_categories")
