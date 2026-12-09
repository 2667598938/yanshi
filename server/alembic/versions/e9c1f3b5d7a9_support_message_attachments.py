"""support message attachments

Revision ID: e9c1f3b5d7a9
Revises: b8d0e2f4c6a8
Create Date: 2026-12-09 08:35:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e9c1f3b5d7a9"
down_revision: str | None = "b8d0e2f4c6a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("support_messages", schema=None) as batch_op:
        batch_op.add_column(sa.Column("attachment_ids", sa.JSON(), nullable=True))
    op.execute("UPDATE support_messages SET attachment_ids = '[]' WHERE attachment_ids IS NULL")
    with op.batch_alter_table("support_messages", schema=None) as batch_op:
        batch_op.alter_column("attachment_ids", nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("support_messages", schema=None) as batch_op:
        batch_op.drop_column("attachment_ids")
