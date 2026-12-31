"""Keep outstanding stable upload receipts until a learning command binds them."""

import json

import sqlalchemy as sa

from alembic import op

revision = "4ec0fdf293ac"
down_revision = "af72d391c8b4"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "attachments",
        sa.Column("mistake_pending", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    # Preserve pre-upgrade, offline clients. A receipt with no recorded binding
    # is indistinguishable from an in-flight command. Never expire it by age.
    db = op.get_bind()
    owners = db.scalars(
        sa.text(
            "SELECT DISTINCT uploader_id FROM attachments WHERE biz_type='mistake' "
            "AND mistake_fingerprint IS NOT NULL AND deleted_at IS NULL"
        )
    )
    for uid in owners:
        pending = set(
            db.scalars(
                sa.text(
                    "SELECT object_key FROM attachments WHERE uploader_id=:uid AND biz_type='mistake' "
                    "AND mistake_fingerprint IS NOT NULL AND deleted_at IS NULL"
                ),
                {"uid": uid},
            )
        )
        for body in db.scalars(
            sa.text("SELECT body FROM learning_records WHERE user_id=:uid AND deleted=0"),
            {"uid": uid},
        ):
            try:
                record = json.loads(body)
            except (TypeError, ValueError):
                continue
            if isinstance(record, dict) and record.get("type") == "mistake":
                for field in ("images", "answerImages"):
                    values = record.get(field)
                    if isinstance(values, list):
                        pending.difference_update(key for key in values if isinstance(key, str))
        if pending:
            db.execute(
                sa.text("UPDATE attachments SET mistake_pending=true WHERE object_key=:key"),
                [{"key": key} for key in pending],
            )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT 1 FROM attachments WHERE mistake_pending LIMIT 1")):
        raise RuntimeError("Bind or explicitly discard pending mistake uploads before downgrade")
    op.drop_column("attachments", "mistake_pending")
