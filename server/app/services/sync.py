"""学习数据同步领域逻辑（本地优先 + 增量同步）。

设计（ARCHITECTURE.md 附录 A）：
- 服务端校验并归一学习记录，客户端不是时长、日期或权限的权威来源。
- expectedRevision 乐观并发：客户端必须基于它读到的最新版本提交，否则 409 RECORD_CONFLICT。
- operationId + 命令内容 sha256 幂等：同一 operationId 重放返回首次结果；同 ID 不同内容 409。
- 记录类型不可变：避免用一个类型的 id 覆盖成另一类型。
- 写事务使用用户行锁；SQLite显式BEGIN IMMEDIATE。进程内RLock仅用于减少本进程竞争，不作为跨进程正确性保证。
"""

import copy
import hashlib
import json
import logging
import threading
from datetime import UTC

from pydantic import ValidationError
from sqlalchemy import BLOB, cast, delete, func, select

from ..database import begin_write_transaction, run_with_locked_retry
from ..errors import ApiError
from ..models import (
    Config,
    LearningChange,
    LearningOperation,
    LearningRecord,
    SessionFact,
    User,
)
from ..schemas.account import ProfileUpdate
from ..schemas.sync import LearningPreferences
from ..time import utcnow
from .session_records import display_record, refresh_facts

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
MAX_OPERATIONS = 200000  # 每账号操作日志上限（硬上限，正常由清理避免触达）
# 日志清理：达到触发线时在同一事务内删最旧的一部分，账号同步永不因
# 日志堆积被永久 413。操作日志保留最新 12 万条幂等记录（客户端重试
# 窗口以分钟/小时计，远小于该保留量）；变更日志保留最新 10 万条，
# 被清理的游标区间以水位记录，旧游标拉取时明确要求全量重同步。
OPERATIONS_WARN_AT = 160000  # 80% 预警
OPERATIONS_PRUNE_AT = 180000  # 90% 触发清理
OPERATIONS_KEEP = 120000
MAX_CHANGES = 200000
CHANGES_KEEP = 100000

logger = logging.getLogger("yanshi.sync")
PRESERVE_IF_OMITTED = ("majorTrack", "planningBudgetMin")

SESSION_MAX_SEC = 180 * 60  # 番茄时长上限 180 分钟
SESSION_MAX_PAUSE_MS = 30 * 60 * 1000  # 单次暂停上限；累计暂停仅用于扣减时长

sync_write_lock = threading.RLock()


def _normalize_session(record: dict) -> dict:
    if record.get("type") != "session":
        return record
    from ..schemas.session import normalize_session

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


def _pruned_through_key(user_id: int) -> str:
    return f"sync:pruned-through:{user_id}"


def pruned_through(db, user_id: int) -> int:
    """已被清理的变更日志水位：id <= 该值的变更可能已不存在。

    游标 since < 水位时增量区间不完整，必须全量重同步；
    since >= 水位时其后变更完整保留，增量语义不受影响。
    """
    row = db.get(Config, _pruned_through_key(user_id))
    if row is None:
        return 0
    try:
        return int(row.config_value)
    except (TypeError, ValueError):
        return 0


def _set_pruned_through(db, user_id: int, value: int) -> None:
    key = _pruned_through_key(user_id)
    row = db.get(Config, key)
    if row is None:
        db.add(Config(config_key=key, config_value=str(value), updated_at=utcnow()))
    elif int(row.config_value or 0) < value:
        row.config_value = str(value)
        row.updated_at = utcnow()


def prune_sync_logs(db, user_id: int) -> dict:
    """清理过旧的操作/变更日志（调用方负责事务提交）。

    只删最旧部分并保留最新 OPERATIONS_KEEP / CHANGES_KEEP 条；
    变更清理同步推进水位，旧游标客户端会收到 fullResync 信号
    而不是静默漏变更。返回本次删除计数。
    """
    deleted = {"operations": 0, "changes": 0}
    op_count = db.scalar(
        select(func.count())
        .select_from(LearningOperation)
        .where(LearningOperation.user_id == user_id)
    )
    if op_count > OPERATIONS_KEEP:
        excess = op_count - OPERATIONS_KEEP
        oldest = db.scalars(
            select(LearningOperation.operation_id)
            .where(LearningOperation.user_id == user_id)
            .order_by(LearningOperation.created_at.asc(), LearningOperation.operation_id.asc())
            .limit(excess)
        ).all()
        if oldest:
            deleted["operations"] = db.execute(
                delete(LearningOperation).where(
                    LearningOperation.user_id == user_id,
                    LearningOperation.operation_id.in_(oldest),
                )
            ).rowcount
    change_count = db.scalar(
        select(func.count()).select_from(LearningChange).where(LearningChange.user_id == user_id)
    )
    if change_count > CHANGES_KEEP:
        excess = change_count - CHANGES_KEEP
        oldest_ids = db.scalars(
            select(LearningChange.id)
            .where(LearningChange.user_id == user_id)
            .order_by(LearningChange.id.asc())
            .limit(excess)
        ).all()
        if oldest_ids:
            watermark = max(oldest_ids)
            deleted["changes"] = db.execute(
                delete(LearningChange).where(
                    LearningChange.user_id == user_id,
                    LearningChange.id <= watermark,
                )
            ).rowcount
            _set_pruned_through(db, user_id, watermark)
    if deleted["operations"] or deleted["changes"]:
        logger.warning(
            "sync logs pruned user_id=%s operations=%s changes=%s pruned_through=%s",
            user_id,
            deleted["operations"],
            deleted["changes"],
            pruned_through(db, user_id),
        )
    return deleted


def list_records(db, user_id: int) -> list[dict]:
    rows = db.scalars(
        select(LearningRecord).where(LearningRecord.user_id == user_id).order_by(LearningRecord.id)
    ).all()
    return [
        {
            "id": r.id,
            "record": None if r.deleted else display_record(db, user_id, json.loads(r.body)),
            "revision": r.revision,
        }
        for r in rows
    ]


def pull_records(db, user_id: int, since: int | None = None):
    latest = (
        db.scalar(
            select(func.coalesce(func.max(LearningChange.id), 0)).where(
                LearningChange.user_id == user_id
            )
        )
        or 0
    )
    # since 落入已被清理的区间时增量不完整：返回全量并明确标记
    # fullResync，客户端应以本次全量为准重建本地状态。
    if since is None or since > latest or since < pruned_through(db, user_id):
        return {
            "records": list_records(db, user_id),
            "cursor": latest,
            "hasMore": False,
            "fullResync": True,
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
        "records": [
            {
                "id": row.id,
                "revision": row.revision,
                "record": None
                if row.deleted
                else display_record(db, user_id, json.loads(row.body)),
            }
            for row in rows
        ],
        "cursor": cursor,
        "hasMore": cursor < latest,
        "fullResync": False,
        "serverTime": int(utcnow().replace(tzinfo=UTC).timestamp() * 1000),
    }


def _validate_record(record_id: str, record):
    if not isinstance(record, dict):
        raise ApiError(400, 40004, "记录内容无效")
    if str(record.get("id")) != record_id:
        raise ApiError(400, 40004, "记录 ID 不一致")
    if record.get("type") not in ALLOWED_TYPES:
        raise ApiError(400, 40004, "不支持的记录类型")
    if any(k in record for k in PROTECTED_KEYS):
        raise ApiError(400, 40004, "记录包含受保护字段")
    if record.get("type") == "task":
        from ..schemas.task import TaskValue

        try:
            parsed = TaskValue.model_validate(record)
        except ValidationError:
            raise ApiError(400, 40004, "任务字段无效，请检查标题、日期和预估分钟") from None
        for key in ("scheduledDay", "originalScheduledDay"):
            if key in record:
                record[key] = getattr(parsed, key)
    if record.get("type") == "timeNode":
        from ..schemas.time_node import TimeNodeValue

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


def execute_commands(db, user_id: int, command_dict: dict, before_commit=None) -> dict:
    # locked 时有限重试：每次深拷贝命令，避免上次尝试的归一化改动污染签名；
    # operationId 幂等保证重试不会重复写入。before_commit 须可重入
    # （当前仅往同一事务加审计行，失败尝试已回滚）。
    return run_with_locked_retry(
        db,
        lambda: _execute_commands_once(db, user_id, copy.deepcopy(command_dict), before_commit),
    )


def _execute_commands_once(db, user_id: int, command_dict: dict, before_commit=None) -> dict:
    changes = command_dict["changes"]
    if len({c["id"] for c in changes}) != len(changes):
        raise ApiError(400, 40004, "一次命令中记录 ID 不可重复")

    signature = canonical_signature(command_dict)

    with sync_write_lock:
        try:
            begin_write_transaction(db)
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
                result = json.loads(previous.result)
                # 幂等命中无写入：必须关闭 BEGIN IMMEDIATE 写事务，
                # 否则会话存续期间一直持有 SQLite 写锁。
                db.rollback()
                return result

            changed = []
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
                    conflict_record = None
                    if old and not old.deleted:
                        conflict_record = json.loads(old.body)
                    raise ApiError(
                        409,
                        40902,
                        "记录已在其他设备更新，请先处理冲突",
                        data={
                            "conflicts": [
                                {
                                    "id": record_id,
                                    "revision": old_revision,
                                    "record": conflict_record,
                                }
                            ]
                        },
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
                    body_text = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
                    if len(body_text.encode("utf-8")) > MAX_RECORD_BYTES:
                        raise ApiError(413, 41301, "单条学习记录过大，请把图片改为附件上传")
                    deleted = 0

                from ..models import TimeNode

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
                # v3 星光：任务 done 0→1 跃迁时发一次星光（ref 只用任务 id，
                # 同一任务取消完成再完成不重复发；删除/未完成不发）。
                if (
                    record
                    and record.get("type") == "task"
                    and record.get("done") == 1
                    and not old_task_done
                ):
                    from .stars import award_task_stars

                    award_task_stars(db, user_id, record_id)
                db.add(
                    LearningChange(
                        user_id=user_id,
                        record_id=record_id,
                        revision=new_revision,
                        record_type=record.get("type") if record else previous_type,
                    )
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
            if op_count >= OPERATIONS_WARN_AT and op_count % 5000 == 0:
                logger.warning(
                    "sync operations near limit user_id=%s count=%s limit=%s",
                    user_id,
                    op_count,
                    MAX_OPERATIONS,
                )
            if op_count >= OPERATIONS_PRUNE_AT:
                # 同事务清理最旧日志，避免账号同步因日志堆积永久 413；
                # 清理后仍超硬上限才拒绝（理论上仅当保留量配置异常时）。
                prune_sync_logs(db, user_id)
                op_count = db.scalar(
                    select(func.count())
                    .select_from(LearningOperation)
                    .where(LearningOperation.user_id == user_id)
                )
            if op_count >= MAX_OPERATIONS:
                raise ApiError(413, 41302, "操作记录达到账号限额，请联系管理员")

            result = {"operationId": command_dict["operationId"], "changed": changed}
            db.add(
                LearningOperation(
                    user_id=user_id,
                    operation_id=command_dict["operationId"],
                    signature=signature,
                    result=json.dumps(result, ensure_ascii=False),
                    created_at=utcnow(),
                )
            )
            if before_commit:
                before_commit(result)
            db.commit()
            return result
        except Exception:
            db.rollback()
            raise
