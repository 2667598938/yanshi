"""Flagged, private post-report intake. No historical backfill."""

import sqlalchemy as sa

from alembic import op

revision = "c36fb0a518e4"
down_revision = "f41ade038c92"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "post_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "reporter_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "post_id", sa.Integer(), sa.ForeignKey("posts.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("reason", sa.String(16), nullable=False),
        sa.Column("rule_version", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("reporter_id", "post_id", name="uq_post_report_reporter_post"),
        sa.CheckConstraint(
            "reason IN ('spam','harassment','privacy','other')", name="ck_post_report_reason"
        ),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT COUNT(*) FROM post_reports")):
        raise RuntimeError("Reports exist: retain schema")
    op.drop_table("post_reports")
