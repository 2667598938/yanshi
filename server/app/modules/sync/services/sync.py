"""学习数据同步领域逻辑（本地优先 + 增量同步）。

设计（ARCHITECTURE.md 附录 A）：
- 服务端校验并归一学习记录，客户端不是时长、日期或权限的权威来源。
- expectedRevision 乐观并发：客户端必须基于它读到的最新版本提交，否则 409 RECORD_CONFLICT。
- operationId + 命令内容 sha256 幂等：同一 operationId 重放返回首次结果（已删除正文改为墓碑）；同 ID 不同内容 409。
- 记录类型不可变：避免用一个类型的 id 覆盖成另一类型。
- 写事务使用用户行锁；SQLite显式BEGIN IMMEDIATE。进程内RLock仅用于减少本进程竞争，不作为跨进程正确性保证。
"""

import hashlib
import json
import threading
from datetime import UTC

from pydantic import ValidationError
from sqlalchemy import BLOB, cast, delete, func, insert, select

from app.database import begin_development_transaction
from app.errors import ApiError
from app.infra.services.deletion_receipts import scrub
from app.models import (
    LearningChange,
    LearningOperation,
    LearningRecord,
    SessionFact,
    TimerLease,
    User,
)
from app.models.learning import LearningOperationRef
from app.modules.account.schemas.account import ProfileUpdate
from app.modules.account.services.session_records import (
    display_record,
    display_records,
    refresh_facts,
)
from app.modules.sync.schemas.sync import LearningPreferences
from app.time import utcnow

# 允许的学习记录类型（与前端 v0.2 的分表对应；userSchool 为梦校）
ALLOWED_TYPES = {
    "subject",
    "session",
    "task",
    "mistake",
    "userSchool",
    "preferences",
    "profile",
    "timeNode",
}
PROTECTED_KEYS = {
    "user_id",
    "userId",
    "owner",
    "apiKey",
    "password",
    "token",
    "revision",
}

MAX_RECORD_BYTES = 2 * 1024 * 1024  # 单条记录 2MB（图片走附件，不应进入 body）
MAX_TOTAL_RECORDS = 20000  # 每账号 2 万条
MAX_TOTAL_BYTES = 20 * 1024 * 1024  # 每账号 20MB
MAX_OPERATIONS = 200000  # 每账号操作日志上限
PRESERVE_IF_OMITTED = ("majorTrack", "planningBudgetMin", "examPlan")

SESSION_MAX_SEC = 180 * 60  # 番茄时长上限 180 分钟
SESSION_MAX_PAUSE_MS = 30 * 60 * 1000  # 单次暂停上限；累计暂停仅用于扣减时长

sync_write_lock = threading.RLock()


def _normalize_session(record: dict) -> dict:
    if record.get("type") != "session":
        return record
    from app.modules.account.schemas.session import normalize_session

    try:
        return normalize_session(record)
    except (ValueError, TypeError, OverflowError, ValidationError):
        raise ApiError(
            422,
            42201,
            "计时记录无效：需提供2026年起的完整起止时间、合法模式及暂停信息",
            data={"record_id": record.get("id")},
        ) from None


def canonical_signature(command_dict: dict) -> str:
    """对解析后的命令做规范化哈希：语义相同即视为同一命令（不受字段顺序/空白影响）。"""
    canonical = json.dumps(command_dict, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _snapshot_rows(db, user_id, rows):
    records = display_records(
        db, user_id, [None if row.deleted else json.loads(row.body) for row in rows]
    )
    return [
        {"id": row.id, "record": record, "revision": row.revision}
        for row, record in zip(rows, records, strict=True)
    ]


def list_records(db, user_id: int) -> list[dict]:
    rows = db.scalars(
        select(LearningRecord).where(LearningRecord.user_id == user_id).order_by(LearningRecord.id)
    ).all()
    return _snapshot_rows(db, user_id, rows)


def pull_records(db, user_id: int, since: int | None = None):
    latest = (
        db.scalar(
            select(func.coalesce(func.max(LearningChange.id), 0)).where(
                LearningChange.user_id == user_id
            )
        )
        or 0
    )
    if since is None or since > latest:
        return {
            "records": list_records(db, user_id),
            "cursor": latest,
            "hasMore": False,
            "serverTime": int(utcnow().replace(tzinfo=UTC).timestamp() * 1000),
        }
    changes = db.scalars(
        select(LearningChange)
        .where(
            LearningChange.user_id == user_id,
            LearningChange.id > since,
        )
        .order_by(LearningChange.id)
        .limit(200)
    ).all()
    ids = {row.record_id for row in changes}
    rows = (
        db.scalars(
            select(LearningRecord).where(
                LearningRecord.user_id == user_id, LearningRecord.id.in_(ids)
            )
        ).all()
        if ids
        else []
    )
    cursor = changes[-1].id if changes else latest
    return {
        "records": _snapshot_rows(db, user_id, rows),
        "cursor": cursor,
        "hasMore": cursor < latest,
        "serverTime": int(utcnow().replace(tzinfo=UTC).timestamp() * 1000),
    }


def _validate_record(record_id: str, record):
    if not isinstance(record, dict):
        raise ApiError(400, 40004, "记录内容无效")
    if record.get("id") != record_id:
        raise ApiError(400, 40004, "记录 ID 不一致")
    if not isinstance(record.get("type"), str) or record["type"] not in ALLOWED_TYPES:
        raise ApiError(400, 40004, "不支持的记录类型")
    if any(k in record for k in PROTECTED_KEYS):
        raise ApiError(400, 40004, "记录包含受保护字段")
    if record.get("type") == "task":
        from app.modules.study.schemas.task import TaskValue

        try:
            parsed = TaskValue.model_validate(record)
        except ValidationError:
            raise ApiError(400, 40004, "任务字段无效，请检查标题、日期和预估分钟") from None
        for key in ("title", "dueDate", "scheduledDay", "originalScheduledDay", "done"):
            if key in record:
                record[key] = getattr(parsed, key)
    if record.get("type") == "timeNode":
        from app.modules.study.schemas.time_node import TimeNodeValue

        try:
            record["value"] = TimeNodeValue.model_validate(record.get("value")).model_dump()
        except ValidationError:
            raise ApiError(400, 40004, "时间节点内容无效") from None
        if len(record_id) > 100:
            raise ApiError(400, 40004, "时间节点标识过长")
    if record.get("type") in {"preferences", "profile"}:
        expected_id = "learning-settings" if record["type"] == "preferences" else "profile"
        if record_id != expected_id or record.get("key") != expected_id:
            raise ApiError(400, 40004, "个人设置记录标识无效")
        try:
            schema = LearningPreferences if record["type"] == "preferences" else ProfileUpdate
            parsed = schema.model_validate(record.get("value"))
            record["value"] = {
                k: v
                for k, v in parsed.model_dump(exclude_unset=record["type"] == "profile").items()
                if v is not None and k not in {"privacy_mode", "is_private_mode"}
            }
            if record["type"] == "preferences":
                for key in PRESERVE_IF_OMITTED:
                    if key not in parsed.model_fields_set:
                        record["value"].pop(key)
        except ValidationError:
            raise ApiError(400, 40004, "个人设置内容无效") from None
    return record["type"]


def _used_bytes(db, user_id: int) -> int:
    dialect = db.bind.dialect.name
    # SQLite: length(CAST(body AS BLOB)) 为字节数；MySQL: OCTET_LENGTH 为字节数
    size_expr = (
        func.length(cast(LearningRecord.body, BLOB))
        if dialect == "sqlite"
        else func.octet_length(LearningRecord.body)
    )
    return int(
        db.scalar(
            select(func.coalesce(func.sum(size_expr), 0)).where(LearningRecord.user_id == user_id)
        )
        or 0
    )


def _conflict_data(record_id, old):
    """The outbox needs the locked server snapshot to isolate just this record."""
    return {
        "conflicts": [
            {
                "id": record_id,
                "revision": old.revision if old else 0,
                "record": json.loads(old.body) if old and not old.deleted else None,
            }
        ]
    }


def _index_receipt(db, uid, operation_id, changes):
    rows = [
        {"user_id": uid, "operation_id": operation_id, "record_id": c["id"]}
        for c in changes
        if c["record"] is not None
    ]
    if rows:
        db.execute(insert(LearningOperationRef), rows)


def _scrub_receipts(db, uid, revisions):
    if not revisions:
        return
    # 旧客户端可能以 Unicode 转义写入回执，不能按原文子串筛选。
    matched = (LearningOperationRef.user_id == uid, LearningOperationRef.record_id.in_(revisions))
    indexed = select(LearningOperationRef.operation_id).where(*matched)
    legacy = select(LearningOperation.operation_id).where(
        LearningOperation.user_id == uid, LearningOperation.refs_indexed == 0
    )
    query = select(LearningOperation).where(
        LearningOperation.user_id == uid,
        LearningOperation.operation_id.in_(indexed.union(legacy)),
    )
    for batch in db.scalars(query.execution_options(yield_per=32)).partitions():
        for entry in batch:
            entry.result = scrub(entry.result, revisions)
            if not entry.refs_indexed:
                _index_receipt(db, uid, entry.operation_id, json.loads(entry.result)["changed"])
                entry.refs_indexed = 1
        db.flush()
    db.execute(delete(LearningOperationRef).where(*matched))


def execute_commands(
    db, user_id: int, command_dict: dict, before_commit=None, *, build_changes=None
) -> dict:
    """Lock and check the original request before deriving any time-sensitive changes."""
    if build_changes is None and command_dict["operationId"].startswith("template:"):
        raise ApiError(400, 40004, "请使用排期模板入口")
    if build_changes is None and command_dict["operationId"].startswith("task-series:"):
        raise ApiError(400, 40004, "请使用重复任务入口")
    signature = canonical_signature(command_dict)

    with sync_write_lock:
        try:
            if (
                db.get_bind().dialect.name == "sqlite"
                and not db.connection().connection.driver_connection.in_transaction
            ):
                begin_development_transaction(db)
            db.scalar(select(User).where(User.id == user_id).with_for_update())
            # 幂等：相同 operationId 已处理过
            previous = db.scalar(
                select(LearningOperation).where(
                    LearningOperation.user_id == user_id,
                    LearningOperation.operation_id == command_dict["operationId"],
                )
            )
            if previous is not None:
                if previous.signature != signature:
                    raise ApiError(409, 40903, "同一操作 ID 不能提交不同内容")
                # 旧版操作可能早于删除清理。重放时再次按当前账号核对。
                ids = [c["id"] for c in json.loads(previous.result)["changed"]]
                removed = dict(
                    db.execute(
                        select(LearningRecord.id, LearningRecord.revision).where(
                            LearningRecord.user_id == user_id,
                            LearningRecord.id.in_(ids),
                            LearningRecord.deleted == 1,
                        )
                    ).all()
                )
                return json.loads(scrub(previous.result, removed))

            changes = build_changes() if build_changes else command_dict["changes"]
            if len({c["id"] for c in changes}) != len(changes):
                raise ApiError(400, 40004, "一次命令中记录 ID 不可重复")
            lease = db.get(TimerLease, user_id)
            changed = []
            tombstones = {}
            weekly_creations = {}
            for change in changes:
                record_id = change["id"]
                record = change["record"]
                expected = change["expectedRevision"]

                old = db.scalar(
                    select(LearningRecord)
                    .where(
                        LearningRecord.user_id == user_id,
                        LearningRecord.id == record_id,
                    )
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
                old_revision = old.revision if old else 0
                # v3 星光：先记下旧任务的完成态（旧 body 随后会被覆盖）。
                old_task_done = False
                if old is not None and not old.deleted:
                    try:
                        _old_body = json.loads(old.body)
                        old_task_done = (
                            _old_body.get("type") == "task" and _old_body.get("done") == 1
                        )
                    except (ValueError, TypeError):
                        old_task_done = False
                if old_revision != expected:
                    raise ApiError(
                        409,
                        40902,
                        "记录已在其他设备更新，请先处理冲突",
                        data=_conflict_data(record_id, old),
                    )

                if record is None:
                    body_text, deleted = "null", 1
                else:
                    record_type = _validate_record(record_id, record)
                    # 番茄记录由服务端重算时长与状态，避免客户端伪造/挂起误差
                    record = _normalize_session(record)
                    if record_type == "profile":
                        user = db.get(User, user_id)
                        for key, value in record["value"].items():
                            setattr(user, key, value)
                    # 类型不可变
                    old_record = {}
                    if old and not old.deleted:
                        old_record = json.loads(old.body)
                        if old_record.get("type") != record_type:
                            raise ApiError(400, 40003, "不能修改记录类型")
                        if record_type == "preferences":
                            previous_preferences = old_record.get("value") or {}
                            for key in PRESERVE_IF_OMITTED:
                                if previous_preferences.get(key) is not None:
                                    record["value"].setdefault(key, previous_preferences[key])
                    if record_type == "mistake":
                        from app.modules.study.services.repetition import validate_progress

                        try:
                            # 排期由锁内服务端函数从旧轮次派生。外部同步体没有 build_changes。
                            if build_changes is None or "schedule" not in command_dict:
                                validate_progress(record, old_record)
                        except ApiError as exc:
                            # An offline rebase can match the revision but fork the answer history.
                            if exc.code == 40902 and build_changes is None:
                                exc.data = _conflict_data(record_id, old)
                            raise
                    if record_type == "timeNode":
                        if "templateSource" in record and record[
                            "templateSource"
                        ] != old_record.get("templateSource"):
                            raise ApiError(409, 40902, "不能修改原始模板版本")
                        if "templateSource" in old_record:
                            record["templateSource"] = old_record["templateSource"]
                    creating_series = build_changes is not None and (
                        "series" in command_dict or "series_edit" in command_dict
                    )
                    if (
                        not creating_series
                        and record_id.startswith("task_occ_")
                        and "recurringSeries" not in old_record
                    ):
                        raise ApiError(409, 40902, "请勿重建已删除的重复任务")
                    if record_type == "task" and not creating_series:
                        meta = old_record.get("recurringSeries")
                        if meta and (not isinstance(meta, dict) or "exception" not in meta):
                            raise ApiError(409, 40902, "旧记录的系列信息无法核实，请先核对")
                        if (
                            "recurringSeries" in record or (meta and meta.get("version", 1) > 1)
                        ) and record.get("recurringSeries") != meta:
                            raise ApiError(
                                409,
                                40902,
                                "重复任务版本已变化，请重新同步",
                                data=_conflict_data(record_id, old),
                            )
                        if meta:
                            edited = any(
                                field in record and record[field] != old_record.get(field)
                                for field in (
                                    "title",
                                    "scheduledDay",
                                    "dueDate",
                                    "dayPeriod",
                                    "subjectId",
                                    "phase",
                                    "estimatedMin",
                                    "acceptCriteria",
                                )
                            )
                            record["recurringSeries"] = {
                                **meta,
                                "exception": meta["exception"] or edited,
                            }
                    if record_type == "task":
                        # Older clients can edit a task without knowing its scheduling fields.
                        if "scheduledDay" in old_record:
                            record.setdefault("scheduledDay", old_record["scheduledDay"])
                        original_day = (
                            old_record.get("originalScheduledDay")
                            or old_record.get("scheduledDay")
                            or record.get("originalScheduledDay")
                            or record.get("scheduledDay")
                        )
                        if original_day:
                            record["originalScheduledDay"] = original_day
                        if old is None and build_changes is None and record.get("weeklyPractice"):
                            weekly_creations[record_id] = record
                        if old_record.get("weeklyPractice"):
                            record["weeklyPractice"] = True
                    body_text = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
                    if len(body_text.encode("utf-8")) > MAX_RECORD_BYTES:
                        raise ApiError(413, 41301, "单条学习记录过大，请把图片改为附件上传")
                    deleted = 0

                # Only the matching settlement can consume a live lease. A delayed
                # batch must not even create a tombstone under the active ID.
                if lease and lease.session_id == record_id:
                    if lease.expires_at > utcnow() and (
                        not record
                        or record["type"] != "session"
                        or record["startedAt"] != lease.started_at
                    ):
                        raise ApiError(409, 40920, "当前计时与同步记录不一致，请核对后再试")
                    db.delete(lease)

                from app.models import TimeNode

                previous_type = (
                    json.loads(old.body).get("type") if old and not old.deleted else None
                )
                if (record and record.get("type") == "timeNode") or previous_type == "timeNode":
                    node = db.get(TimeNode, (user_id, record_id))
                    if record is None or record.get("type") != "timeNode":
                        if node:
                            db.delete(node)
                    else:
                        if not node:
                            node = TimeNode(user_id=user_id, id=record_id)
                            db.add(node)
                        for key, value in record["value"].items():
                            setattr(node, key, value)
                new_revision = old_revision + 1
                if deleted:
                    tombstones[record_id] = new_revision
                elif old and old.deleted:
                    # 旧库的墓碑可能早于回执清理。在编号复用前保护历史正文。
                    tombstones[record_id] = old_revision
                if old:
                    old.body = body_text
                    old.revision = new_revision
                    old.deleted = deleted
                    old.updated_at = utcnow()
                else:
                    db.add(
                        LearningRecord(
                            user_id=user_id,
                            id=record_id,
                            body=body_text,
                            revision=new_revision,
                            deleted=deleted,
                            updated_at=utcnow(),
                        )
                    )
                changed.append({"id": record_id, "record": record, "revision": new_revision})
                # 首次完成才奖励，取消完成、重新完成、删除后还原均沿用原任务身份。
                if (
                    record
                    and record.get("type") == "task"
                    and record.get("done") == 1
                    and not old_task_done
                ):
                    from app.modules.study.services.stars import award_task_once

                    award_task_once(db, user_id, record_id)
                db.add(
                    LearningChange(
                        user_id=user_id,
                        record_id=record_id,
                        revision=new_revision,
                        record_type=record.get("type") if record else previous_type,
                    )
                )

            if weekly_creations:
                from app.modules.study.services.weekly import conflicting_slots

                db.flush()
                collisions = conflicting_slots(db, user_id, weekly_creations)
                if collisions:
                    raise ApiError(
                        409,
                        40902,
                        "当天已有同科排期，请核对离线周计划",
                        data={"conflicts": collisions},
                    )

            if any(
                (c["record"] and c["record"].get("type") == "session")
                or db.get(SessionFact, (user_id, c["id"]))
                for c in changes
            ):
                refresh_facts(db, user_id, {c["id"] for c in changes})
                for item in changed:
                    item["record"] = display_record(db, user_id, item["record"])

            # 配额（超了则整体回滚，不写入）
            total = db.scalar(
                select(func.count())
                .select_from(LearningRecord)
                .where(LearningRecord.user_id == user_id)
            )
            if total > MAX_TOTAL_RECORDS or _used_bytes(db, user_id) > MAX_TOTAL_BYTES:
                raise ApiError(413, 41301, "学习数据超出账号限额（2 万条 / 20MB）")
            op_count = db.scalar(
                select(func.count())
                .select_from(LearningOperation)
                .where(LearningOperation.user_id == user_id)
            )
            if op_count >= MAX_OPERATIONS:
                raise ApiError(413, 41302, "操作记录达到账号限额，请联系管理员")

            _scrub_receipts(db, user_id, tombstones)
            result = {"operationId": command_dict["operationId"], "changed": changed}
            db.add(
                LearningOperation(
                    user_id=user_id,
                    operation_id=command_dict["operationId"],
                    signature=signature,
                    refs_indexed=1,
                    result=json.dumps(result, ensure_ascii=False),
                    created_at=utcnow(),
                )
            )
            db.flush()
            _index_receipt(db, user_id, command_dict["operationId"], changed)
            if before_commit:
                before_commit(result)
            db.commit()
            return result
        except Exception:
            db.rollback()
            raise
