"""Retain the verified write location for committed attachments."""

import sqlalchemy as sa

from alembic import op

revision = "3be78b59d413"
down_revision = "4ec0fdf293ac"
branch_labels = None
depends_on = None


def upgrade():
    # Current environment settings are not evidence of a historical location.
    op.add_column("attachments", sa.Column("location_tag", sa.String(64), nullable=True))
    for table in ("attachments", "attachment_writes"):
        op.create_index(f"ix_{table}_location", table, ["storage_backend", "location_tag"])


def downgrade():
    db = op.get_bind()
    if db.dialect.name == "postgresql":
        db.execute(sa.text("LOCK TABLE attachments IN ACCESS EXCLUSIVE MODE"))
    elif db.dialect.name == "sqlite":
        db.execute(sa.text("UPDATE attachments SET location_tag = NULL WHERE 0"))
    if db.scalar(sa.text("SELECT 1 FROM attachments WHERE location_tag IS NOT NULL LIMIT 1")):
        raise RuntimeError("Cannot discard recorded attachment storage locations")
    for table in ("attachments", "attachment_writes"):
        op.drop_index(f"ix_{table}_location", table_name=table)
    op.drop_column("attachments", "location_tag")
