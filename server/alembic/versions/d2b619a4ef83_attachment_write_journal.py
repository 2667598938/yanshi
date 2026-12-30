"""Keep object writes discoverable across process failure before commit."""

import sqlalchemy as sa

from alembic import op

revision = "d2b619a4ef83"
down_revision = "c63de28a91f4"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "attachment_writes",
        sa.Column("object_key", sa.String(255), primary_key=True),
        sa.Column("storage_backend", sa.String(12), nullable=False),
        sa.Column("location_tag", sa.String(64), nullable=False),
        sa.Column("retry_at", sa.DateTime, nullable=False),
    )
    op.create_index("ix_attachment_writes_retry_at", "attachment_writes", ["retry_at"])


def downgrade():
    if not op.get_context().as_sql and op.get_bind().scalar(
        sa.text("SELECT 1 FROM attachment_writes LIMIT 1")
    ):
        raise RuntimeError("Reconcile pending attachment writes before downgrading")
    op.drop_table("attachment_writes")
