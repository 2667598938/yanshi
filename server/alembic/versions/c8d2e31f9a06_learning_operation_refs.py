"""为学习回执建立按账号隔离的正文引用索引。保留旧写入端的未索引标记。"""

import json

import sqlalchemy as sa

from alembic import op

revision = "c8d2e31f9a06"
down_revision = "b085f1fc2c41"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "learning_operations",
        sa.Column("refs_indexed", sa.Integer(), nullable=False, server_default="0"),
    )
    refs = op.create_table(
        "learning_operation_refs",
        sa.Column("user_id", sa.Integer(), primary_key=True),
        sa.Column("record_id", sa.String(500), primary_key=True),
        sa.Column("operation_id", sa.String(100), primary_key=True),
        sa.ForeignKeyConstraint(
            ["user_id", "operation_id"],
            ["learning_operations.user_id", "learning_operations.operation_id"],
            ondelete="CASCADE",
        ),
    )
    db = op.get_bind()
    # 只派生定位键，不改签名或回执。分页遍历主键，避免一次加载全部 JSON。
    ops = sa.table(
        "learning_operations",
        sa.column("user_id"),
        sa.column("operation_id"),
        sa.column("result"),
        sa.column("refs_indexed"),
    )
    uid, oid = ops.c.user_id, ops.c.operation_id
    query = sa.select(uid, oid, ops.c.result).order_by(uid, oid).limit(32)
    page = query
    while rows := db.execute(page).all():
        entries = []
        for user, operation, text in rows:
            changes = json.loads(text)["changed"]
            # 早期 AI 导入仅存编号和版本，无正文可索引。原回执仍用于消息编号保护。
            entries.extend(
                dict(user_id=user, operation_id=operation, record_id=k)
                for k in {row["id"] for row in changes if row.get("record") is not None}
            )
        if entries:
            db.execute(refs.insert(), entries)
        user, operation, _ = rows[-1]
        page = query.where(sa.tuple_(uid, oid) > (user, operation))
    db.execute(ops.update().values(refs_indexed=1))
    op.create_index(
        "ix_learning_operations_refs_indexed",
        "learning_operations",
        ["user_id", "refs_indexed", "operation_id"],
    )


def downgrade():
    # 只移除可重建的索引和标记，不删除回执、身份、历史版本或墓碑。
    op.drop_table("learning_operation_refs")
    op.drop_index("ix_learning_operations_refs_indexed", table_name="learning_operations")
    op.drop_column("learning_operations", "refs_indexed")
