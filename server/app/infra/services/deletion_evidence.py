"""从可信的后续 SQLite 状态导出最小删除清单，只作用于指定参照的临时副本。"""

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import make_url

from app.infra.services import withdrawals
from app.infra.services.restore_isolation import MARKER

MAX_BYTES = 20 * 1024**2


def confirmed_deletions(db, candidates, *, restoring):
    """只使用新版库明确记录的本人删除操作。两次普通修改也会产生版本跳号。"""
    query = (
        "SELECT result FROM ref.learning_operations WHERE user_id=?"
        if restoring
        else "SELECT result FROM main.learning_operations WHERE user_id=?"
    )
    recreated = {}
    for uid in {key[0] for key in candidates}:
        for (text,) in db.execute(query, (uid,)):
            for change in json.loads(text).get("changed", []):
                key = (uid, change["id"])
                if key not in candidates or "record" not in change or change["record"] is not None:
                    continue
                low, high = candidates[key]
                revision = change.get("revision")
                if type(revision) is int and low < revision < high:
                    recreated[key] = max(revision, recreated.get(key, 0))
    return recreated


def collect(settings, reference, manifest, output):
    if not settings.is_sqlite:
        raise ValueError("删除清单仅支持 SQLite")
    source = Path(make_url(settings.database_url).database).resolve()
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        db.execute("ATTACH DATABASE ? AS ref", (reference.as_uri() + "?mode=ro",))
        db.execute("BEGIN")
        if db.execute("SELECT 1 FROM system_config WHERE config_key=?", (MARKER,)).fetchone():
            raise ValueError("不能用隔离恢复副本推断后续删除")
        if (
            not db.execute("SELECT 1 FROM ref.users").fetchone()
            or db.execute("""
            SELECT 1 FROM ref.users a WHERE NOT EXISTS (
            SELECT 1 FROM main.users b WHERE a.id=b.id AND a.created_at=b.created_at)
        """).fetchone()
        ):
            raise ValueError("删除清单缺少同源账号，需人工核验")
        if db.execute("""
            SELECT 1 FROM ref.learning_records a
            LEFT JOIN main.learning_records b ON b.user_id=a.user_id AND b.id=a.id
            WHERE b.id IS NULL OR b.revision<a.revision
        """).fetchone():
            raise ValueError("删除清单来源不完整或学习版本落后")
        # 同号重建时只采信明确的旧删除回执，不能从版本跳号推断曾经删除。
        records = db.execute("""
            SELECT a.user_id,a.id,b.revision FROM ref.learning_records a
            JOIN main.learning_records b ON a.user_id=b.user_id AND a.id=b.id
            WHERE a.deleted=0 AND b.deleted=1 AND b.revision>a.revision
        """).fetchall()
        candidates = {
            (u, k): (old, new)
            for u, k, old, new in db.execute("""
                SELECT a.user_id,a.id,a.revision,b.revision FROM ref.learning_records a
                JOIN main.learning_records b ON a.user_id=b.user_id AND a.id=b.id
                WHERE a.deleted=0 AND b.deleted=0 AND b.revision>a.revision+1
            """)
        }
        recreated = confirmed_deletions(db, candidates, restoring=False)
        records.extend((*key, revision) for key, revision in recreated.items())
        attachments = db.execute("""
            SELECT a.uploader_id,a.object_key FROM ref.attachments a
            WHERE a.deleted_at IS NULL AND NOT EXISTS (
              SELECT 1 FROM main.attachments b WHERE a.uploader_id=b.uploader_id
              AND a.object_key=b.object_key AND a.created_at=b.created_at
              AND a.biz_type=b.biz_type AND a.storage_backend=b.storage_backend
              AND b.deleted_at IS NULL)
        """).fetchall()
        removed = withdrawals.collect(db)
    data = json.dumps(
        {
            "format": 2,
            "withdrawals": removed,
            "reference": manifest["files"]["database.sqlite"]["sha256"],
            "created_at": datetime.now(UTC).isoformat(),
            "records": sorted(records),
            "attachments": sorted(attachments),
        },
        ensure_ascii=False,
    ).encode()
    if len(data) > MAX_BYTES:
        raise ValueError("删除清单过大，请改用较新的完整快照")
    with open(output, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)) as file:
        file.write(data)
    return hashlib.sha256(data).hexdigest()


def apply(reference, manifest, evidence, digest):
    with Path(evidence).open("rb") as file:
        data = file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("删除清单大小或摘要错误")
    doc = json.loads(data)
    if (
        type(doc.get("format")) is not int
        or doc["format"] not in (1, 2)
        or ("withdrawals" in doc) != (doc["format"] == 2)
        or doc["reference"] != manifest["files"]["database.sqlite"]["sha256"]
        or datetime.fromisoformat(doc["created_at"])
        <= datetime.fromisoformat(manifest["created_at"])
    ):
        raise ValueError("删除清单与最后可信参照不符")
    # 只修改已经校验、待丢弃的临时参照。外部输入不参与文件路径拼接。
    with closing(sqlite3.connect(reference)) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        if doc["format"] == 2:
            withdrawals.apply(db, doc["withdrawals"])
        for uid, rid, rev in doc["records"]:
            if type(uid) is not int or type(rev) is not int or not isinstance(rid, str):
                raise ValueError("删除记录格式错误")
            if (
                db.execute(
                    """UPDATE learning_records SET deleted=1,body='null',revision=?
                   WHERE user_id=? AND id=? AND deleted=0 AND revision<?""",
                    (rev, uid, rid, rev),
                ).rowcount
                != 1
            ):
                raise ValueError("删除记录账号、编号或版本不符")
        for uid, key in doc["attachments"]:
            if (
                type(uid) is not int
                or not isinstance(key, str)
                or db.execute(
                    """UPDATE attachments SET deleted_at=CURRENT_TIMESTAMP
                   WHERE uploader_id=? AND object_key=? AND deleted_at IS NULL""",
                    (uid, key),
                ).rowcount
                != 1
            ):
                raise ValueError("删除附件账号或标识不符")
    return doc["created_at"], doc["format"]
