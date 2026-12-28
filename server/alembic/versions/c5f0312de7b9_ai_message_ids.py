"""Keep deleted SQLite message IDs reserved for AI task receipts."""

import sqlalchemy as sa

from alembic import op

revision = "c5f0312de7b9"
down_revision = "ea2c9bd047d1"
branch_labels = None
depends_on = None


def receipt_floor(db):
    # 旧版回执仅存于同步操作表。只认标准十进制编号，避免把普通操作号
    # 中的任意数字前缀或超出客户端整数精度的值写入全库序列。
    return db.scalar(
        sa.text("""
            SELECT max(message_id) FROM (
                SELECT message_id FROM ai_task_imports
                UNION ALL
                SELECT CAST(substr(operation_id, length('ai-task-import-') + 1) AS INTEGER) AS mid
                FROM learning_operations
                WHERE operation_id GLOB 'ai-task-import-[1-9]*'
                  AND operation_id = 'ai-task-import-' || mid
                  AND mid <= 9007199254740991
            )
        """)
    )


def rebuild(db, autoincrement):
    # 重建时不能触发 ai_wallet_runs.message_id 的 ON DELETE SET NULL。
    if db.scalar(sa.text("PRAGMA foreign_keys")):
        raise RuntimeError("Use the isolated Alembic SQLite connection for this migration")
    with op.batch_alter_table(
        "ai_messages", recreate="always", table_kwargs={"sqlite_autoincrement": autoincrement}
    ):
        pass


def upgrade():
    db = op.get_bind()
    if db.dialect.name != "sqlite":
        return
    floor = receipt_floor(db)
    rebuild(db, True)
    if floor:
        # 表内现存最大编号由 SQLite 复制时维护。回执可能指向已删除的更高编号。
        db.execute(
            sa.text("UPDATE sqlite_sequence SET seq=max(seq, :floor) WHERE name='ai_messages'"),
            {"floor": floor},
        )


def downgrade():
    db = op.get_bind()
    if db.dialect.name != "sqlite":
        return
    if receipt_floor(db):
        raise RuntimeError("AI task receipts exist: retain schema or restore a verified backup")
    rebuild(db, False)
