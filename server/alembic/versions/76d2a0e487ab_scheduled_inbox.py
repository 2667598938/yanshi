"""Queue scheduled notices and campaigns without retroactive mass delivery."""

from datetime import UTC, datetime

import sqlalchemy as sa

from alembic import op

revision = "76d2a0e487ab"
down_revision = "f7834a9c60bd"
branch_labels = None
depends_on = None

TABLES = ("notices", "marketing_campaigns")


def upgrade():
    now = datetime.now(UTC).replace(tzinfo=None)
    for name in TABLES:
        op.add_column(
            name, sa.Column("inbox_state", sa.String(12), nullable=False, server_default="pending")
        )
        table = sa.table(
            name,
            sa.column("status"),
            sa.column("starts_at", sa.DateTime()),
            sa.column("inbox_state"),
        )
        op.execute(
            table.update()
            .where(
                table.c.status != "draft",
                sa.or_(
                    table.c.status != "published",
                    table.c.starts_at.is_(None),
                    table.c.starts_at <= now,
                ),
            )
            .values(inbox_state="legacy")
        )


def downgrade():
    for name in TABLES:
        if (
            op.get_bind()
            .execute(
                sa.text(
                    f"SELECT 1 FROM {name} WHERE inbox_state = 'off' OR (status='published' AND inbox_state='pending') LIMIT 1"
                )
            )
            .first()
        ):
            raise RuntimeError("存在静默或待投递配置，旧版无法保留，请先核对回退计划")
    for name in TABLES:
        op.drop_column(name, "inbox_state")
