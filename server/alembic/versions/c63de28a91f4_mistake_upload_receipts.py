"""Deduplicate retries of a private mistake image in the same slot."""

import sqlalchemy as sa

from alembic import op

revision = "c63de28a91f4"
down_revision = "b87ed13f6c02"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("attachments", sa.Column("mistake_fingerprint", sa.String(64), nullable=True))
    op.create_index(
        "uq_attachment_mistake_upload",
        "attachments",
        ["uploader_id", "mistake_fingerprint"],
        unique=True,
    )


def downgrade():
    op.drop_index("uq_attachment_mistake_upload", table_name="attachments")
    op.drop_column("attachments", "mistake_fingerprint")
