from logging.config import fileConfig

from sqlalchemy import create_engine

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
    return not (type_ == "table" and name and name.startswith(_FTS_PREFIXES))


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
    engine = create_engine(settings.database_url)
    sqlite = engine.dialect.name == "sqlite"
    scope = engine.begin() if sqlite else engine.connect()
    with scope as connection:
        # 旧版 sqlite3 不会为 DDL 自动开启事务。在 Alembic 配置前显式开启，
        # 让整个命令共用外层事务。后续版本拒绝降级时，前面删掉的表也要回滚。
        if sqlite and not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN")
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            compare_type=True,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
