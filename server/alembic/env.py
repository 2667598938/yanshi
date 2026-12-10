from logging.config import fileConfig

from sqlalchemy import create_engine, event

import app.models  # noqa: F401  确保所有模型已注册到 metadata
from alembic import context
from app.config import Settings
from app.database import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = Settings()
target_metadata = Base.metadata
_FTS_PREFIXES = ("help_articles_fts", "help_feedback_fts")


def include_object(object_, name, type_, reflected, compare_to):
    """FTS5 虚拟表由迁移显式维护，不参与模型与数据库的自动差异比较。"""
    if type_ == "table" and name and name.startswith(_FTS_PREFIXES):
        return False
    return True


def run_migrations_offline():
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        render_as_batch=True,
        compare_type=True,
        literal_binds=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    engine = create_engine(
        settings.database_url,
        connect_args={"timeout": 15} if settings.is_sqlite else {},
    )
    if settings.is_sqlite:
        # 迁移连接与应用连接一致地开 WAL/busy_timeout（抢锁等待而非立即失败）。
        # FK 不能在迁移期保持 ON：Alembic SQLite batch 模式重建父表
        # （建临时表→拷贝→DROP 旧表→改名）时，DROP 父表的隐式 DELETE
        # 在子行存在时立即 FK 失败，defer_foreign_keys 对此也不生效
        # （已实测：带 learning_records 子行时 DROP TABLE users 报错）。
        # 按 SQLite 官方 schema 变更流程：迁移期 FK OFF，迁移完成后
        # 强制 PRAGMA foreign_key_check，有违规即报错中止。
        @event.listens_for(engine, "connect")
        def configure_sqlite(connection, _):
            connection.execute("PRAGMA foreign_keys=OFF")
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA busy_timeout=15000")

    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            compare_type=True,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()
            if settings.is_sqlite:
                violations = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                if violations:
                    raise RuntimeError(
                        f"迁移后 foreign_key_check 发现 {len(violations)} 处外键违规，"
                        f"首例：{violations[0]}"
                    )


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
