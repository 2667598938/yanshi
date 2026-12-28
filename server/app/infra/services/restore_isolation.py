"""恢复副本的标识跟随数据库。隔离演练不复用原对象存储或后台投递。"""

import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from sqlalchemy.engine import make_url

from app.config import Settings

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
        excluded = set()
        if "attachments" in tables:
            # 包中没有远端字节。包括已进入物理删除队列的行，均不得再解析为可操作的后端。
            external = db.execute(
                """UPDATE attachments SET storage_backend='isolated',
                   deleted_at=coalesce(deleted_at,CURRENT_TIMESTAMP)
                   WHERE storage_backend IS NOT 'local'"""
            ).rowcount
            excluded = {
                key
                for (key,) in db.execute(
                    "SELECT object_key FROM attachments WHERE deleted_at IS NOT NULL"
                )
            }
        # 仅在最终发布隔离副本时收紧一次。内部参照库须保留原始版本以比对身份。
        if "users" in tables:
            db.execute("UPDATE users SET token_version=token_version+1, is_private_mode=1")
        if "refresh_tokens" in tables:
            db.execute(
                "UPDATE refresh_tokens SET revoked_at=CURRENT_TIMESTAMP WHERE revoked_at IS NULL"
            )
        if "recovery_requests" in tables:
            db.execute(
                "UPDATE recovery_requests SET status='revoked' WHERE status IN ('queued','sent')"
            )
        if "room_members" in tables:
            db.execute("""UPDATE room_members SET sharing_confirmed=0,
                          share_grant=NULL, share_revision=lower(hex(randomblob(16)))""")
        if "transient_states" in tables:
            db.execute("DELETE FROM transient_states")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("隔离后外键检查失败")
    # 旧包可能带有迁移到外部存储前的同名残留。仅处理已校验的临时副本，
    # 不将数据库里的对象键拼成文件路径。未登记的历史本地文件沿用旧版行为。
    removed = 0
    uploads = staging / "uploads"
    if excluded:
        for path in uploads.rglob("*"):
            if path.is_file() and path.relative_to(uploads).as_posix() in excluded:
                path.unlink()
                removed += 1
    return {
        "external_objects": external,
        "files_removed": removed,
        "maintenance_disabled": True,
        "login_required": True,
    }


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
    # 仅沿用已验证的本地参数，其余取字段默认值，不再从环境或 .env 载入渠道凭据。
    # 演练只在单进程内保留会话。每次启动都与原实例和其他副本隔离。
    return Settings.model_construct(
        database_url=settings.database_url,
        environment=settings.environment,
        jwt_secret=secrets.token_hex(48),
        admin_email="",
        workspace_operators=[],
        auth_password_only=True,
        registration_open=False,
        commerce_payment_mode="disabled",
        room_ice_servers="[]",
        image_directory=uploads,
        mail_directory=mail,
        mail_console=False,
    )
