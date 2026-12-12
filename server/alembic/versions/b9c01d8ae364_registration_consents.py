"""Record observed registration policy receipts only; never backfill historical users."""

import sqlalchemy as sa
from alembic import op

revision = "b9c01d8ae364"
down_revision = "a4c2b8e01d73"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "registration_consents",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("document_key", sa.String(32), primary_key=True),
        sa.Column("document_version", sa.String(32), primary_key=True),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("document_set_id", sa.String(64), nullable=False),
        sa.Column("accepted_at", sa.DateTime(), nullable=False),
    )


def downgrade():
    op.drop_table("registration_consents")
