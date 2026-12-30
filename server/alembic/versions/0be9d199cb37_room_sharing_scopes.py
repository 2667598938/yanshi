"""Reconfirm legacy sharing without removing existing seats or personal records."""

import sqlalchemy as sa

from alembic import op

revision = "0be9d199cb37"
down_revision = "e75bac8149df"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "room_members",
        sa.Column("share_revision", sa.String(32), server_default="", nullable=False),
    )
    op.add_column(
        "room_members", sa.Column("share_options", sa.Text(), server_default="{}", nullable=False)
    )
    op.add_column("room_members", sa.Column("share_until", sa.DateTime()))
    op.add_column(
        "room_presence",
        sa.Column("task_client_id", sa.String(500), server_default="", nullable=False),
    )
    op.execute("UPDATE room_join_applies SET accept_sharing = false WHERE status = 'pending'")
    op.create_table(
        "room_focus_intervals",
        sa.Column(
            "member_id",
            sa.Integer(),
            sa.ForeignKey("room_members.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("session_id", sa.String(500), primary_key=True),
        sa.Column("start_ms", sa.BigInteger(), primary_key=True),
        sa.Column("end_ms", sa.BigInteger(), nullable=False),
    )


def downgrade():
    # The old service interprets confirmation as full archive access.
    op.execute("UPDATE room_members SET sharing_confirmed = false")
    op.execute("UPDATE room_join_applies SET accept_sharing = false WHERE status = 'pending'")
    op.drop_table("room_focus_intervals")
    op.drop_column("room_presence", "task_client_id")
    op.drop_column("room_members", "share_until")
    op.drop_column("room_members", "share_options")
    op.drop_column("room_members", "share_revision")
