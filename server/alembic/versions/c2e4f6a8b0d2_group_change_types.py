"""Typed group change cursor; no private-record tombstone IDs are exposed."""

import json
import logging

from alembic import op
import sqlalchemy as sa

revision = "c2e4f6a8b0d2"
down_revision = "b1d3f5a7c9e1"
branch_labels = None
depends_on = None

logger = logging.getLogger("alembic.runtime.migration")


def upgrade():
    op.add_column(
        "learning_changes", sa.Column("record_type", sa.String(24), nullable=True)
    )
    # Historical deletions have no body/type. New clients start with a full snapshot;
    # never guess a private tombstone's type from its identifier.
    connection = op.get_bind()
    rows = connection.execute(
        sa.text("SELECT user_id, id, body FROM learning_records WHERE deleted=0")
    ).all()
    skipped = 0
    for uid, rid, body in rows:
        # 存量 body 可能损坏（非法 JSON、非对象、type 非字符串/超长）：
        # 跳过该行并记录，绝不让一条坏数据崩掉整个升级；其 record_type
        # 保持 NULL，与历史删除记录同等对待。
        try:
            parsed = json.loads(body)
        except (ValueError, TypeError):
            parsed = None
        kind = parsed.get("type") if isinstance(parsed, dict) else None
        if not isinstance(kind, str) or not kind or len(kind) > 24:
            skipped += 1
            continue
        connection.execute(
            sa.text(
                "UPDATE learning_changes SET record_type=:kind WHERE user_id=:uid AND record_id=:rid"
            ),
            {"kind": kind, "uid": uid, "rid": rid},
        )
    if skipped:
        logger.warning(
            "c2e4f6a8b0d2: skipped %d learning_records with unparsable body/type",
            skipped,
        )


def downgrade():
    op.drop_column("learning_changes", "record_type")
