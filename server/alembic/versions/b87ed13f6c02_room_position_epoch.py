"""Fence explicit room changes without inferring a visit from old heartbeats."""

import sqlalchemy as sa

from alembic import op

revision = "b87ed13f6c02"
down_revision = "0be9d199cb37"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "room_positions",
        sa.Column(
            "user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("room_id", sa.Integer, sa.ForeignKey("rooms.id")),
        sa.Column("device_id", sa.String(80)),
        sa.Column("epoch", sa.BigInteger, nullable=False),
        sa.Column("last_seq", sa.BigInteger, nullable=False),
    )
    op.create_index("ix_room_positions_room_id", "room_positions", ["room_id"])


def downgrade():
    op.drop_table("room_positions")
