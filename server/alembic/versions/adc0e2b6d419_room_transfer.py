"""Two-party room ownership transfer; existing room rows are untouched."""

import sqlalchemy as sa

from alembic import op

revision = "adc0e2b6d419"
down_revision = "e3f4a5b6c7d8"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "room_transfers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("room_id", sa.Integer(), sa.ForeignKey("rooms.id"), nullable=False),
        sa.Column("giver_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("recipient_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("member_id", sa.Integer(), nullable=False),
        sa.Column("member_joined", sa.DateTime(), nullable=False),
        sa.Column("owner_epoch", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("deadline", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("accepted_at", sa.DateTime()),
        sa.Column("closed_at", sa.DateTime()),
        sa.Column("decision", sa.String(10)),
    )
    op.create_index("ix_room_transfers_room_id", "room_transfers", ["room_id"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT COUNT(*) FROM room_transfers")):
        raise RuntimeError("Room transfer records exist: retain schema")
    op.drop_table("room_transfers")
