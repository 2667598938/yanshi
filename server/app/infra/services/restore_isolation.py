"""恢复副本的标识跟随数据库。隔离演练不复用原对象存储或后台投递。"""

import sqlite3
from contextlib import closing
from pathlib import Path

from sqlalchemy.engine import make_url

MARKER = "restore:isolated"


def isolate_copy(staging):
    with closing(sqlite3.connect(staging / "database.sqlite")) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "system_config" not in tables:
            raise ValueError("无法标记隔离副本，请核对备份结构")
        db.execute(
            """INSERT INTO system_config(config_key, config_value, updated_at)
               VALUES (?, 'true', CURRENT_TIMESTAMP) ON CONFLICT(config_key) DO NOTHING""",
            (MARKER,),
        )
        external = 0
        if "attachments" in tables:
            # 包中没有远端字节。包括已进入物理删除队列的行，均不得再解析为可操作的后端。
            external = db.execute(
                """UPDATE attachments SET storage_backend='isolated',
                   deleted_at=coalesce(deleted_at,CURRENT_TIMESTAMP)
                   WHERE storage_backend IS NOT 'local'"""
            ).rowcount
        if "transient_states" in tables:
            db.execute("DELETE FROM transient_states")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("隔离后外键检查失败")
    return {"external_objects": external, "maintenance_disabled": True}


def isolated(db):
    from app.models import Config

    return db.get_bind().dialect.name == "sqlite" and db.get(Config, MARKER) is not None


def local_settings(settings):
    if not settings.is_sqlite:
        return settings
    database = make_url(settings.database_url).database
    if not database or not Path(database).is_file():
        return settings
    path = Path(database).resolve()
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        if (
            not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='system_config'"
            ).fetchone()
            or not db.execute(
                "SELECT 1 FROM system_config WHERE config_key=?", (MARKER,)
            ).fetchone()
        ):
            return settings
    if settings.environment not in {"test", "development"}:
        raise RuntimeError("隔离恢复副本仅支持本机演练")
    uploads, mail = path.parent / "uploads", path.parent / "mail"
    if uploads.is_symlink() or mail.is_symlink():
        raise RuntimeError("恢复副本目录不允许符号链接")
    return settings.model_copy(
        update={
            "image_storage": "local",
            "image_directory": uploads,
            "qiniu_access_key": "",
            "qiniu_secret_key": "",
            "smtp_host": "",
            "mail_directory": mail,
            "mail_console": False,
        }
    )
