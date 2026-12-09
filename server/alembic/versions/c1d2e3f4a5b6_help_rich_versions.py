"""help rich content, revisions and feedback audit

Revision ID: c1d2e3f4a5b6
Revises: b4d6f8a0c2e4
Create Date: 2026-12-09 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c1d2e3f4a5b6"
down_revision: str | None = "b4d6f8a0c2e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("help_articles", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("content_format", sa.String(length=12), server_default="plain", nullable=False)
        )
        batch_op.add_column(
            sa.Column("image_keys", sa.JSON(), server_default=sa.text("'[]'"), nullable=False)
        )
        batch_op.add_column(
            sa.Column("version", sa.Integer(), server_default="1", nullable=False)
        )

    op.create_table(
        "help_article_revisions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("article_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.String(length=240), server_default="", nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_format", sa.String(length=12), server_default="plain", nullable=False),
        sa.Column("image_keys", sa.JSON(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=12), server_default="draft", nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["article_id"], ["help_articles.id"]),
        sa.ForeignKeyConstraint(["category_id"], ["help_categories.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("article_id", "version", name="uq_help_revision_version"),
    )
    with op.batch_alter_table("help_article_revisions", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_help_article_revisions_article_id"), ["article_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_help_article_revisions_created_at"), ["created_at"], unique=False
        )

    op.create_table(
        "help_feedback_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("feedback_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("note", sa.String(length=500), server_default="", nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["feedback_id"], ["help_feedback.id"]),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("help_feedback_events", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_help_feedback_events_feedback_id"), ["feedback_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_help_feedback_events_created_at"), ["created_at"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("help_feedback_events", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_help_feedback_events_created_at"))
        batch_op.drop_index(batch_op.f("ix_help_feedback_events_feedback_id"))
    op.drop_table("help_feedback_events")
    with op.batch_alter_table("help_article_revisions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_help_article_revisions_created_at"))
        batch_op.drop_index(batch_op.f("ix_help_article_revisions_article_id"))
    op.drop_table("help_article_revisions")
    with op.batch_alter_table("help_articles", schema=None) as batch_op:
        batch_op.drop_column("version")
        batch_op.drop_column("image_keys")
        batch_op.drop_column("content_format")
