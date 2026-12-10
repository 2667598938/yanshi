"""数据库引擎与 SQLite 写事务串行化。

SQLite 没有行锁，写路径靠 ``BEGIN IMMEDIATE`` 在读检查之前取得 RESERVED
锁，把「先查后写」串行化。注意 pysqlite 驱动只在首条 DML 前自动开启
deferred 事务，纯 SELECT 不开启 driver 事务——所以鉴权等前置读本身不会
让 ``BEGIN IMMEDIATE`` 失效；真正的失效场景是：

1. 检查（名额/限购/状态计数）发生在 ``BEGIN IMMEDIATE`` 之前，锁只串行
   化了写入、没串行化判断（各服务须先 ``begin_write_transaction`` 再查）；
2. 本请求此前已 flush 过 DML，driver 已在 deferred 事务中，此时再发
   ``BEGIN IMMEDIATE`` 会报错、旧代码直接跳过，写升级可能撞
   SQLITE_BUSY_SNAPSHOT（busy_timeout 对它不生效）；
3. identity map 里缓存的是加锁前读到的旧快照（如 user.vip_until），
   加锁后不失效就会基于旧值写回（lost update）。

``begin_write_transaction`` 统一处理以上三点：无事务则 BEGIN IMMEDIATE
并 expire_all 强制锁内重读；已在只读 deferred 事务则回滚后重开
immediate；已在本助手开启的 immediate 事务则幂等返回；已写入的事务
无法升级（已持有写锁），原样返回 False。
"""

import time
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .errors import ApiError, is_database_locked

BUSY_TIMEOUT_MS = 15000
_TXN_MODE_KEY = "yanshi_txn_mode"
_TXN_WROTE_KEY = "yanshi_txn_wrote"
_DML_PREFIXES = ("INSERT", "UPDATE", "DELETE", "REPLACE")


class Base(DeclarativeBase):
    pass


def _driver_connection(db):
    return db.connection().connection.driver_connection


def begin_write_transaction(db):
    """为 SQLite 写路径开启 BEGIN IMMEDIATE 事务；返回是否已持有写锁语义。

    非 SQLite 返回 False（靠 ``with_for_update`` 行锁串行化）。
    调用方必须在做任何名额/状态检查之前调用本函数，且此前不能有未提交
    写入需要保留——有待提交写入时无法升级事务，本函数不做任何事并
    返回 False，调用方应把检查挪到写入之前。
    """
    if db.get_bind().dialect.name != "sqlite":
        return False
    connection = db.connection()
    if connection.info.get(_TXN_MODE_KEY) == "immediate":
        return True
    if _driver_connection(db).in_transaction:
        if db.new or db.dirty or db.deleted or connection.info.get(_TXN_WROTE_KEY):
            # 已写入的 deferred 事务无法升级为 immediate；它已持有写锁，
            # 但此前的检查不在锁内，调用方需自行保证顺序。
            return False
        # 只读 deferred 事务：结束旧快照，改开 immediate。
        db.rollback()
        connection = db.connection()
    connection.exec_driver_sql("BEGIN IMMEDIATE")
    connection.info[_TXN_MODE_KEY] = "immediate"
    if not (db.new or db.dirty or db.deleted):
        # 丢弃加锁前缓存的旧快照，后续属性访问在锁内重读。
        db.expire_all()
    return True


def begin_development_transaction(db):
    """旧名称保留兼容；语义见 :func:`begin_write_transaction`。"""
    return begin_write_transaction(db)


def run_with_locked_retry(db, fn, *, attempts=3):
    """执行写操作；撞 database is locked 时有限重试，最终转明确 503。

    busy_timeout 已让 BEGIN IMMEDIATE 在锁上等待；若单次尝试已经等了
    很久仍 locked，说明有长写事务，继续重试只会成倍拉长请求，直接
    返回 503。快速失败（BUSY_SNAPSHOT 等）才值得重试。``fn`` 必须可
    重入：每次都在锁内重查幂等/状态，失败尝试已回滚、无副作用残留。
    """
    for attempt in range(attempts):
        started = time.monotonic()
        try:
            return fn()
        except OperationalError as exc:
            if not is_database_locked(exc):
                raise
            db.rollback()
            waited = time.monotonic() - started
            if attempt == attempts - 1 or waited > 2:
                raise ApiError(
                    503, 50301, "系统繁忙，请稍后重试", detail="database is locked"
                ) from exc
            time.sleep(0.05 * (2**attempt))
    raise AssertionError("unreachable")  # pragma: no cover


def make_database(url):
    sqlite = url.startswith("sqlite:")
    if sqlite and ":memory:" not in url:
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        url,
        pool_pre_ping=True,
        connect_args={"check_same_thread": False, "timeout": BUSY_TIMEOUT_MS / 1000}
        if sqlite
        else {},
    )
    if sqlite:

        @event.listens_for(engine, "connect")
        def configure(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")

        @event.listens_for(engine, "before_cursor_execute")
        def track_writes(connection, _cursor, statement, _params, _context, _executemany):
            if statement.lstrip().upper().startswith(_DML_PREFIXES):
                connection.info[_TXN_WROTE_KEY] = True

        @event.listens_for(engine, "commit")
        @event.listens_for(engine, "rollback")
        def clear_txn_state(connection):
            connection.info.pop(_TXN_MODE_KEY, None)
            connection.info.pop(_TXN_WROTE_KEY, None)

        @event.listens_for(engine, "reset")
        def clear_pooled_txn_state(_dbapi_connection, connection_record, _reset_state):
            # info 字典随连接池记录复用；会话未提交直接关闭时也要清掉，
            # 否则下一次借出会误以为已在 immediate 事务中。
            connection_record.info.pop(_TXN_MODE_KEY, None)
            connection_record.info.pop(_TXN_WROTE_KEY, None)

    sessions = sessionmaker(engine, expire_on_commit=False)
    return engine, sessions
