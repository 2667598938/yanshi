"""Separate study consent from admission. Existing records have unknown origin."""

import sqlalchemy as sa

from alembic import op

revision = "f9a2c807d145"
down_revision = "d61c7a930ef2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("room_members", sa.Column("share_revision", sa.String(32)))
    op.add_column("room_members", sa.Column("share_grant", sa.JSON(none_as_null=True)))
    op.add_column("learning_records", sa.Column("share_origin_at", sa.DateTime()))


def downgrade():
    # Old applications equate membership with full history. Even an empty
    # grant would be unsafe to roll back while memberships exist.
    if op.get_bind().scalar(sa.text("SELECT 1 FROM room_members LIMIT 1")):
        raise RuntimeError("已有房间成员，旧版本会扩大共享权限。请保留当前结构并向前修复。")
    op.drop_column("learning_records", "share_origin_at")
    op.drop_column("room_members", "share_grant")
    op.drop_column("room_members", "share_revision")
