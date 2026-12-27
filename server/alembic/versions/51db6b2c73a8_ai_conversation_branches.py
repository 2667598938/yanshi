"""Link conversation branches to their source messages."""

import sqlalchemy as sa
from alembic import op

revision = "51db6b2c73a8"
down_revision = "ab56cf0a8d23"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_conversation_branches",
        sa.Column(
            "conversation_id",
            sa.Integer(),
            sa.ForeignKey("ai_conversations.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "parent_id", sa.Integer(), sa.ForeignKey("ai_conversations.id", ondelete="SET NULL")
        ),
        sa.Column("message_id", sa.Integer(), sa.ForeignKey("ai_messages.id", ondelete="SET NULL")),
        sa.Column("request_id", sa.String(36), nullable=False),
        sa.UniqueConstraint("parent_id", "request_id"),
    )
    op.create_table(
        "ai_inherited_messages",
        sa.Column(
            "conversation_id",
            sa.Integer(),
            sa.ForeignKey("ai_conversations.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "message_id",
            sa.Integer(),
            sa.ForeignKey("ai_messages.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_index("ix_ai_inherited_messages_message_id", "ai_inherited_messages", ["message_id"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT 1 FROM ai_conversation_branches LIMIT 1")):
        raise RuntimeError("已有对话分支，降级将丢失引用。请保留数据并向前修复。")
    op.drop_table("ai_inherited_messages")
    op.drop_table("ai_conversation_branches")
