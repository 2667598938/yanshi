"""Persist the edit revision of each custom mistake reason."""

import sqlalchemy as sa

from alembic import op

revision = "af72d391c8b4"
down_revision = "c2a5417fe9d6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "user_error_types",
        sa.Column("revision", sa.BigInteger(), nullable=False, server_default="1"),
    )


def downgrade():
    # Resetting a used revision could make an old confirmation valid after re-upgrade.
    if op.get_bind().scalar(sa.text("SELECT 1 FROM user_error_types WHERE revision > 1 LIMIT 1")):
        raise RuntimeError("Custom mistake reasons have been edited: retain schema")
    with op.batch_alter_table("user_error_types") as batch:
        batch.drop_column("revision")
