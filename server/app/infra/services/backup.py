"""SQLite一致性快照、文件校验清单，以及只恢复到新目录的可演练恢复。"""

import hashlib
import json
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from sqlalchemy.engine import make_url

from app.infra.services import deletion_evidence
from app.infra.services.deletion_receipts import scrub
from app.infra.services.restore_isolation import isolate_copy, local_settings


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_backup_file(archive, name, path):
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as source, archive.open(name, "w", force_zip64=True) as stored:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            stored.write(block)
            digest.update(block)
            size += len(block)
    return {"sha256": digest.hexdigest(), "bytes": size}


def create_backup(settings, output, *, verify_restore=False):
    if not settings.is_sqlite:
        raise ValueError("此工具只备份SQLite；MySQL请使用事务一致性数据库备份工具")
    settings = local_settings(settings)
    source = Path(make_url(settings.database_url).database).resolve()
    if not source.is_file():
        raise ValueError("数据库文件不存在")
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
    destination = output / f"yanshi-backup-{stamp}.zip"
    with tempfile.TemporaryDirectory(prefix=".yanshi-backup-", dir=output) as scratch:
        staging = Path(scratch)
        snapshot = staging / "database.sqlite"
        with (
            closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src,
            closing(sqlite3.connect(snapshot)) as dst,
        ):
            src.backup(dst)
        with closing(sqlite3.connect(snapshot.as_uri() + "?mode=ro", uri=True)) as db:
            has_attachments = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='attachments'"
            ).fetchone()
            active_attachments = (
                db.execute(
                    "SELECT object_key, storage_backend, size_bytes FROM attachments WHERE deleted_at IS NULL"
                ).fetchall()
                if has_attachments
                else []
            )
            excluded_keys = (
                {
                    key
                    for (key,) in db.execute(
                        "SELECT object_key FROM attachments "
                        "WHERE deleted_at IS NOT NULL OR storage_backend IS NOT 'local'"
                    )
                }
                if has_attachments
                else set()
            )
        has_cloud_objects = any(backend != "local" for _, backend, _ in active_attachments)
        expected_local_sizes = {
            "uploads/" + key: size
            for key, backend, size in active_attachments
            if backend == "local"
        }
        files = {"database.sqlite": snapshot}
        uploads = Path(settings.image_directory).resolve()
        # Legacy local attachments can coexist with new Qiniu uploads after migration.
        if uploads.exists():
            for path in uploads.rglob("*"):
                if path.is_file() and not path.is_symlink():
                    key = path.relative_to(uploads).as_posix()
                    if key not in excluded_keys:
                        files["uploads/" + key] = path
        if not expected_local_sizes.keys() <= files.keys():
            raise ValueError("备份缺少数据库中仍有效的本地附件")
        manifest = {
            "format": 1,
            "created_at": datetime.now(UTC).isoformat(),
            "storage": settings.image_storage,
            "objects_included": settings.image_storage == "local" and not has_cloud_objects,
            "remote_objects_included": False,
            "local_objects_included": len(files) > 1,
            "files": {},
        }
        pending = staging / destination.name
        with zipfile.ZipFile(pending, "x", zipfile.ZIP_DEFLATED) as archive:
            for name, path in files.items():
                metadata = write_backup_file(archive, name, path)
                expected_size = expected_local_sizes.get(name, 0)
                if expected_size > 0 and metadata["bytes"] != expected_size:
                    raise ValueError("备份的本地附件大小与数据库记录不一致")
                manifest["files"][name] = metadata
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        if verify_restore:
            try:
                verify_and_restore(pending, staging / "restored")
            except Exception:
                destination.with_suffix(".zip.unverified").hardlink_to(pending)
                raise
        destination.hardlink_to(pending)
    return destination


def propagate_privileged_policy(db):
    # 仅在较新的可信完整参照含有生效版本时推进。不能把旧授权带回新实例。
    if not db.execute(
        "SELECT 1 FROM ref.sqlite_master WHERE type='table' AND name='privileged_policy'"
    ).fetchone():
        return
    policy = db.execute(
        "SELECT revision,fingerprint FROM ref.privileged_policy WHERE id=1"
    ).fetchone()
    if not policy:
        return
    if not db.execute(
        "SELECT 1 FROM main.sqlite_master WHERE type='table' AND name='privileged_policy'"
    ).fetchone():
        raise ValueError("旧快照不支持高权限配置版本，请先在隔离副本升级结构")
    current = db.execute(
        "SELECT revision,fingerprint FROM main.privileged_policy WHERE id=1"
    ).fetchone()
    if current and current != policy and current[0] >= policy[0]:
        raise ValueError("高权限配置版本冲突，请核对可信参照")
    db.execute(
        """INSERT INTO main.privileged_policy (id, revision, fingerprint) VALUES (1, ?, ?)
        ON CONFLICT(id) DO UPDATE SET revision=excluded.revision,fingerprint=excluded.fingerprint""",
        policy,
    )


def propagate_deletions(db):
    # 完整同源参照中已撤销的绑定不能在旧副本重新成为登录凭据。
    db.execute("""UPDATE main.users AS u SET status='banned'
        WHERE u.status='active' AND EXISTS (SELECT 1 FROM main.registration_proofs a
            WHERE a.user_id=u.id AND a.confirmed_at IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM ref.registration_proofs b WHERE b.user_id=a.user_id
            AND b.intent_hash=a.intent_hash AND b.email_hash=a.email_hash
            AND b.confirmed_at=a.confirmed_at AND b.expires_at=a.expires_at
            AND b.legal_version=a.legal_version))""")
    db.execute("""DELETE FROM main.registration_proofs AS a
        WHERE a.confirmed_at IS NULL OR NOT EXISTS (
            SELECT 1 FROM main.users u WHERE u.id=a.user_id AND u.status='active')""")
    db.execute("""DELETE FROM main.user_auth AS a WHERE NOT EXISTS (
        SELECT 1 FROM main.users u WHERE u.id=a.user_id AND u.status='active') OR NOT EXISTS (
        SELECT 1 FROM ref.user_auth b WHERE b.user_id=a.user_id AND b.provider=a.provider
        AND b.provider_uid=a.provider_uid AND b.created_at=a.created_at)""")
    # 仅接收显式墓碑。对同一账号和记录同时处理同步增量、派生表与旧操作回执。
    removed = {}
    candidates = {
        (uid, rid): (low, high)
        for uid, rid, low, high in db.execute("""
            SELECT a.user_id,a.id,a.revision,b.revision FROM main.learning_records a
            JOIN ref.learning_records b ON b.user_id=a.user_id AND b.id=a.id
            JOIN main.users u ON u.id=a.user_id
            JOIN ref.users v ON v.id=u.id AND v.created_at=u.created_at
            WHERE a.deleted=0 AND b.deleted=0 AND b.revision>a.revision+1""")
    }
    recreated = deletion_evidence.confirmed_deletions(db, candidates, restoring=True)
    tombstones = db.execute("""
        SELECT a.user_id,a.id,max(a.revision+1,b.revision),a.body FROM main.learning_records a
        JOIN ref.learning_records b ON b.user_id=a.user_id AND b.id=a.id
        JOIN main.users u ON u.id=a.user_id
        JOIN ref.users v ON v.id=u.id AND v.created_at=u.created_at
        WHERE a.deleted=0 AND b.deleted=1""").fetchall()
    for (uid, rid), revision in recreated.items():
        (body,) = db.execute(
            "SELECT body FROM main.learning_records WHERE user_id=? AND id=?", (uid, rid)
        ).fetchone()
        tombstones.append((uid, rid, revision, body))
    for uid, rid, revision, body in tombstones:
        removed.setdefault(uid, {})[rid] = revision
        db.execute(
            """UPDATE main.learning_records SET body='null',deleted=1,revision=?,
                    updated_at=CURRENT_TIMESTAMP WHERE user_id=? AND id=?""",
            (revision, uid, rid),
        )
        db.execute(
            """INSERT INTO main.learning_changes (user_id,record_id,record_type,revision)
                    VALUES (?,?,?,?)""",
            (uid, rid, json.loads(body).get("type"), revision),
        )
        db.execute("DELETE FROM main.time_nodes WHERE user_id=? AND id=?", (uid, rid))
        db.execute("DELETE FROM main.session_facts WHERE user_id=? AND record_id=?", (uid, rid))
    count = sum(map(len, removed.values()))
    # 旧版本已经删除的学习记录也可能在回执中残留，不限于本次新删除的记录。
    for (uid,) in db.execute("SELECT DISTINCT user_id FROM main.learning_records WHERE deleted=1"):
        revisions = dict(
            db.execute(
                "SELECT id,revision FROM main.learning_records WHERE user_id=? AND deleted=1",
                (uid,),
            )
        )
        for key, text in db.execute(
            "SELECT operation_id,result FROM main.learning_operations WHERE user_id=?", (uid,)
        ):
            result = scrub(text, revisions)
            if result != text:
                db.execute(
                    "UPDATE main.learning_operations SET result=? WHERE user_id=? AND operation_id=?",
                    (result, uid, key),
                )
    # 完整快照中卡片、录分、高光和快捷槽是物理删除。主键可能已被复用。
    for table in ("v3_cloze_cards", "v3_paper_scores", "v3_highlights", "v3_quick_task_slots"):
        count += db.execute(f"""DELETE FROM main.{table} AS a
            WHERE EXISTS (SELECT 1 FROM main.users u JOIN ref.users v
                ON v.id=u.id AND v.created_at=u.created_at WHERE u.id=a.user_id)
            AND NOT EXISTS (SELECT 1 FROM ref.{table} b
                WHERE b.user_id=a.user_id AND b.id=a.id AND b.created_at=a.created_at)""").rowcount
    if db.execute(
        "SELECT 1 FROM main.sqlite_master WHERE type='table' AND name='study_passages'"
    ).fetchone():
        # 新表只在含这些功能的旧快照中存在。资料键与标注键均为服务端随机标识。
        for table, extra in (("study_passage_marks", " AND a.id=b.id"), ("study_passages", "")):
            count += db.execute(f"""DELETE FROM main.{table} AS a
                WHERE EXISTS (SELECT 1 FROM main.users u JOIN ref.users v
                    ON v.id=u.id AND v.created_at=u.created_at WHERE u.id=a.user_id)
                AND NOT EXISTS (SELECT 1 FROM ref.{table} b WHERE b.user_id=a.user_id
                    AND a.key=b.key AND a.version=b.version{extra})""").rowcount
    return count


def reconcile_privacy(staging, original, reference, latest, *, previous_at):
    """可信同源新快照只用于收紧旧副本权限。新副本隔离，仍须核对其余业务变更。"""
    if datetime.fromisoformat(latest["created_at"]) <= datetime.fromisoformat(previous_at):
        raise ValueError("必须提供较新的同源隐私参照备份")
    with closing(sqlite3.connect(staging / "database.sqlite", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute(
            "ATTACH DATABASE ? AS ref", ((reference / "database.sqlite").as_uri() + "?mode=ro",)
        )
        if not db.execute(
            "SELECT 1 FROM main.users u JOIN ref.users v ON u.id=v.id AND u.created_at=v.created_at"
        ).fetchone():
            raise ValueError("隐私参照无同源账户，拒绝恢复")
        # 不能由旧快照恢复会话、工单或明细共享。失去同一凭据或授权的账户隔离待核。
        with db:
            db.execute("""UPDATE main.users AS u SET status='banned' WHERE status='active' AND NOT EXISTS
                (SELECT 1 FROM ref.users v WHERE u.id=v.id AND u.created_at=v.created_at
                AND v.status='active' AND v.password_hash=u.password_hash AND v.email=u.email
                AND v.phone IS u.phone AND v.role=u.role AND v.token_version=u.token_version)""")
            propagate_privileged_policy(db)
            deleted = propagate_deletions(db)
            db.execute("""UPDATE main.attachments AS a SET deleted_at=CURRENT_TIMESTAMP
                WHERE deleted_at IS NULL AND NOT EXISTS (SELECT 1 FROM ref.attachments b
                JOIN main.users u ON u.id=a.uploader_id AND u.status='active'
                JOIN ref.users v ON v.id=u.id AND v.created_at=u.created_at AND v.status='active'
                WHERE a.object_key=b.object_key AND a.storage_backend=b.storage_backend
                AND a.uploader_id=b.uploader_id AND a.biz_type=b.biz_type AND a.created_at=b.created_at AND b.deleted_at IS NULL)""")
            allowed = {
                "uploads/" + row[0]
                for row in db.execute(
                    "SELECT object_key FROM main.attachments WHERE storage_backend='local' AND deleted_at IS NULL"
                )
            }
            if any(
                original["files"].get(key) != latest["files"].get(key)
                or key not in original["files"]
                for key in allowed
            ):
                raise ValueError("参照附件内容不一致")
            removed = 0
            for key in original["files"]:
                if key.startswith("uploads/") and key not in allowed and (staging / key).is_file():
                    (staging / key).unlink()
                    removed += 1
            if db.execute("PRAGMA main.foreign_key_check").fetchone():
                raise ValueError("恢复后外键检查失败")
    return {
        "files_removed": removed,
        "records_deleted": deleted,
        "reference_at": latest["created_at"],
        "isolation_required": True,
    }


def export_deletions(settings, reference, output):
    with tempfile.TemporaryDirectory(dir=Path(output).resolve().parent) as scratch:
        base = Path(scratch) / "reference"
        manifest = _restore(reference, base, publish=False)
        return deletion_evidence.collect(settings, base / "database.sqlite", manifest, output)


def verify_and_restore(
    archive_path,
    target=None,
    *,
    privacy_reference=None,
    privacy_updates=(),
    deletions=None,
    deletions_sha256=None,
):
    if (deletions is not None or deletions_sha256 is not None) and not (
        privacy_reference and deletions and deletions_sha256
    ):
        raise ValueError("删除清单需要可信参照和独立核对的摘要")
    return _restore(
        archive_path,
        target,
        privacy_reference,
        privacy_updates,
        publish=True,
        deletions=deletions,
        deletions_sha256=deletions_sha256,
    )


def _restore(
    archive_path,
    target,
    privacy_reference=None,
    privacy_updates=(),
    *,
    publish,
    deletions=None,
    deletions_sha256=None,
):
    if privacy_updates and not privacy_reference:
        raise ValueError("追加快照需要初始隐私参照")
    if privacy_reference and not target:
        raise ValueError("隐私参照只用于隔离恢复")
    target = Path(target).resolve() if target else None
    if target and target.exists():
        raise ValueError("恢复目标必须是尚不存在的新目录，禁止覆盖现有数据")
    if target and not target.parent.is_dir():
        raise ValueError("恢复目标的父目录不存在")
    with zipfile.ZipFile(archive_path) as archive:
        entries = archive.infolist()
        if len(entries) > 100000 or sum(e.file_size for e in entries) > 10 * 1024**3:
            raise ValueError("备份超过校验上限（10GB/10万项）")
        names = [e.filename for e in entries]
        if len(names) != len(set(names)):
            raise ValueError("备份包含重复文件名")
        for entry in entries:
            name = PurePosixPath(entry.filename)
            if (
                name.is_absolute()
                or ".." in name.parts
                or "\\" in entry.filename
                or ":" in entry.filename
            ):
                raise ValueError("备份包含非法路径")
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("备份不允许符号链接")
        if "manifest.json" not in names:
            raise ValueError("备份缺少校验清单")
        if archive.getinfo("manifest.json").file_size > 20 * 1024**2:
            raise ValueError("校验清单过大")
        manifest = json.loads(archive.read("manifest.json"))
        if manifest.get("format") != 1 or not isinstance(manifest.get("files"), dict):
            raise ValueError("备份格式不支持")
        if (
            set(names) != set(manifest["files"]) | {"manifest.json"}
            or "database.sqlite" not in manifest["files"]
        ):
            raise ValueError("备份文件与清单不一致")
        # 所有内容先解到独立临时目录，完成校验后才创建最终恢复目录。
        with tempfile.TemporaryDirectory(
            prefix=".yanshi-restore-", dir=target.parent if target else None
        ) as scratch:
            staging = Path(scratch) / "data"
            staging.mkdir(mode=0o700)
            for name, expected in manifest["files"].items():
                path = staging.joinpath(*PurePosixPath(name).parts)
                path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(name) as src, path.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                if path.stat().st_size != expected["bytes"] or sha256(path) != expected["sha256"]:
                    raise ValueError("备份文件校验失败：" + name)
            with closing(
                sqlite3.connect((staging / "database.sqlite").as_uri() + "?mode=ro", uri=True)
            ) as db:
                if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("数据库完整性校验失败")
                if db.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("数据库外键校验失败")
                # 清单与压缩包可能一致地漏掉或截短旧附件。只按数据库登记查清单，
                # 不把对象键解析成路径，也不访问远程存储。
                if db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='attachments'"
                ).fetchone():
                    for key, size in db.execute(
                        "SELECT object_key, size_bytes FROM attachments "
                        "WHERE deleted_at IS NULL AND storage_backend='local'"
                    ):
                        meta = manifest["files"].get("uploads/" + key)
                        if not meta or (size > 0 and meta["bytes"] != size):
                            raise ValueError("备份缺少有效本地附件或大小与数据库不一致")
            if privacy_reference:
                previous_at = manifest["created_at"]
                removed = deleted = 0
                for i, source in enumerate([privacy_reference, *privacy_updates]):
                    with tempfile.TemporaryDirectory(dir=scratch) as temp:
                        reference = Path(temp) / "reference"
                        latest = _restore(source, reference, publish=False)
                        if deletions and i == len(privacy_updates):
                            exported_at, deletion_format = deletion_evidence.apply(
                                reference / "database.sqlite", latest, deletions, deletions_sha256
                            )
                        report = reconcile_privacy(
                            staging,
                            manifest,
                            reference,
                            latest,
                            previous_at=previous_at,
                        )
                    previous_at = report["reference_at"]
                    removed += report["files_removed"]
                    deleted += report["records_deleted"]
                manifest["privacy"] = {
                    **report,
                    "files_removed": removed,
                    "records_deleted": deleted,
                    "references": 1 + len(privacy_updates),
                }
                if deletions:
                    manifest["privacy"].update(
                        deletions_sha256=deletions_sha256,
                        deletions_exported_at=exported_at,
                        deletions_format=deletion_format,
                    )
            if target:
                if publish:
                    manifest["isolation"] = isolate_copy(staging)
                staging.rename(target)
    return manifest
