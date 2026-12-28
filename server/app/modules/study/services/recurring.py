"""PLAN-D05。只生成用户预览并确认的有限日期集合，固定学习日，不派生完成或计时事实。"""

import json
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select

from app.errors import ApiError
from app.models import LearningOperation, LearningRecord, TimerLease
from app.modules.study.services import repetition
from app.modules.study.services.records import record_type
from app.modules.sync.services.sync import canonical_signature, execute_commands
from app.time import utcnow

ZONE = "Asia/Shanghai"
MAX_DATES = 30
PREFIX = "task-series:"


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Rule(Input):
    frequency: Literal["daily", "weekdays", "weekly", "monthly"]
    start: str = Field(max_length=10)
    count: int | None = Field(default=None, ge=1, le=MAX_DATES)
    until: str | None = Field(default=None, max_length=10)
    weekdays: list[int] = Field(default_factory=list, max_length=7)
    interval: int = Field(default=1, ge=1, le=52)


class Task(Input):
    title: str = Field(min_length=1, max_length=200)
    subjectId: str = Field(default="other", min_length=1, max_length=100)
    phase: Literal["base", "intensive", "pastpaper", "sprint", "custom"] = "custom"
    estimatedMin: int = Field(default=0, ge=0, le=1440)
    acceptCriteria: str = Field(default="", max_length=500)


class Confirmation(Input):
    series_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{12,48}$")
    rule: Rule
    dates: list[str] = Field(min_length=1, max_length=MAX_DATES)
    task: Task
    confirmed: bool

    @field_validator("confirmed")
    @classmethod
    def require_confirmation(cls, value):
        if not value:
            raise ValueError("请先核对任务日期")
        return value


def day(value):
    try:
        result = date.fromisoformat(value)
        if result.isoformat() == value and 1970 <= result.year <= 9900:
            return result
    except ValueError:
        pass
    raise ApiError(400, 40004, "请选择有效日期")


def occurrences(rule, *, after=None):
    if (rule.count is None) == (rule.until is None):
        raise ApiError(400, 40004, "请在次数和结束日期中选择一项")
    start = day(rule.start)
    end = day(rule.until) if rule.until is not None else None
    days = set(rule.weekdays)
    if rule.frequency == "weekly":
        if not days or len(days) != len(rule.weekdays) or not days <= set(range(1, 8)):
            raise ApiError(400, 40004, "请勾选不重复的星期")
    elif days or rule.interval != 1:
        raise ApiError(400, 40004, "只有按周重复可以选择星期和周间隔")
    if end and end < start:
        raise ApiError(400, 40004, "结束日期早于开始日期")
    cursor = max(start, after + timedelta(days=1)) if after else start
    dates = []
    # 每次仅预览一个有上限的窗口。按起始日所在的周一分组，月末不存在则跳过。
    while end is None or cursor <= end:
        if cursor.year > 9900:
            raise ApiError(400, 40004, "排期超出支持的日期范围")
        week = ((cursor - start).days + start.weekday()) // 7
        if (
            rule.frequency == "daily"
            or (rule.frequency == "weekdays" and cursor.isoweekday() <= 5)
            or (
                rule.frequency == "weekly"
                and week % rule.interval == 0
                and cursor.isoweekday() in days
            )
            or (rule.frequency == "monthly" and cursor.day == start.day)
        ):
            if len(dates) >= MAX_DATES:
                raise ApiError(400, 40004, "一次最多生成 30 项，请缩短日期范围")
            dates.append(cursor.isoformat())
            if len(dates) == rule.count:
                break
        cursor += timedelta(days=1)
    if not dates:
        raise ApiError(400, 40004, "所选范围内没有任务日期")
    return dates


def receipt(series_id, result):
    return {"series_id": series_id, "task_ids": [c["id"] for c in result["changed"]]}


def lookup(db, uid, series_id):
    op = db.get(LearningOperation, (uid, PREFIX + series_id))
    if not op:
        raise ApiError(404, 40401, "未查到当前账号的重复任务回执")
    result = json.loads(op.result)
    if not result["changed"] or not all(
        (c.get("record") or {}).get("recurringSeries", {}).get("id") == series_id
        or (c.get("record") is None and c["id"].startswith("task_occ_" + series_id + "_"))
        for c in result["changed"]
    ):
        raise ApiError(404, 40401, "没有重复任务回执")
    return receipt(series_id, result)


def confirm(db, uid, body):
    def materialize():
        dates = occurrences(body.rule)
        if dates != body.dates:
            raise ApiError(409, 40902, "日期与预览不一致，请重新预览")
        return materialize_dates(body.series_id, dates, body.task.model_dump(), body.rule, 1)

    command = {"operationId": PREFIX + body.series_id, "series": body.model_dump()}
    result = execute_commands(db, uid, command, build_changes=materialize)
    return receipt(body.series_id, result)


def materialize_dates(series_id, dates, task_fields, rule, version):
    now = repetition.now_ms()
    changes = []
    for dt in dates:
        key = series_id + ":" + dt + "@" + ZONE
        task_id = "task_occ_" + series_id + "_" + dt
        task = {
            **task_fields,
            "id": task_id,
            "type": "task",
            "scheduledDay": dt,
            "originalScheduledDay": dt,
            "dueDate": "",
            "done": 0,
            "doneAt": None,
            "createdAt": now,
            "recurringSeries": {
                "id": series_id,
                "version": version,
                "zone": ZONE,
                "occurrenceKey": key,
                "rule": rule.model_dump(),
                "exception": False,
            },
        }
        changes.append({"id": task_id, "expectedRevision": 0, "record": task})
    return changes


class TaskPatch(Task):
    title: str | None = Field(default=None, min_length=1, max_length=200)


class Edit(Input):
    scope: Literal["following", "all_unstarted"]
    anchor: str = Field(min_length=1, max_length=100)
    anchor_revision: int = Field(ge=1)
    task: TaskPatch
    rule: Rule | None = None


class ApplyEdit(Edit):
    operation_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{12,32}$")
    snapshot: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirmed: bool


def edit_prefix(series_id):
    return f"{PREFIX}edit:{series_id}:"


def plan_edit(db, uid, series_id, body):
    # 原始回执决定成员和顺序，不能按客户端提供的 ID 清单扩大范围。
    ids = members(db, uid, series_id)
    if body.anchor not in ids:
        raise ApiError(404, 40401, "没有找到这个重复任务")
    rows = {
        r.id: r
        for r in db.scalars(
            select(LearningRecord)
            .where(LearningRecord.user_id == uid, LearningRecord.id.in_(ids))
            .execution_options(populate_existing=True)
        )
    }
    anchor = rows.get(body.anchor)
    if not anchor or anchor.deleted or anchor.revision != body.anchor_revision:
        raise ApiError(409, 40902, "选中的任务已经变化，请同步后重新预览")
    lease = db.get(TimerLease, uid)
    if lease and lease.expires_at > utcnow():
        # 旧版计时租约没有任务 ID，无法排除正在计时的实例。
        raise ApiError(409, 40920, "请先结算当前计时，再调整重复任务")
    worked = set()
    for raw in db.scalars(
        select(LearningRecord.body).where(
            LearningRecord.user_id == uid, LearningRecord.deleted == 0, record_type(db) == "session"
        )
    ):
        task_id = json.loads(raw).get("taskId")
        if isinstance(task_id, str):
            worked.add(task_id)
    today = (utcnow() + timedelta(hours=8)).date().isoformat()
    first = ids.index(body.anchor) if body.scope == "following" else 0
    candidates = []
    reserved = set()
    states = []
    for i, key in enumerate(ids):
        row = rows.get(key)
        if not row or row.deleted:
            states.append((key, None))
            continue
        task = json.loads(row.body)
        meta = task.get("recurringSeries") or {}
        if meta.get("id") != series_id or meta.get("zone") != ZONE:
            raise ApiError(409, 40902, "重复任务的来源无法核对")
        current = task["scheduledDay"]
        blocked = (
            i < first
            or task.get("done")
            or task.get("doneAt")
            or task.get("startedAt")
            or key in worked
            or meta["exception"]
            or current < today
        )
        states.append((key, row.revision, bool(blocked)))
        if blocked:
            reserved.add(current)
        else:
            candidates.append((row, task))
    if not candidates:
        raise ApiError(409, 40902, "所选范围内没有可调整的未来任务")
    version = next_version(db, uid, series_id)
    patch = body.task.model_dump(exclude_unset=True, exclude_none=True)
    if not patch and not body.rule:
        raise ApiError(400, 40004, "请选择需要调整的字段")
    dates = []
    if body.rule:
        if body.rule.until is not None or body.rule.count is not None:
            raise ApiError(400, 40004, "范围调整不能增删实例")
        rule = body.rule.model_copy(update={"count": len(candidates)})
        dates = occurrences(rule)
        if dates[0] < today or reserved.intersection(dates):
            raise ApiError(409, 40902, "新排期已过期或与保留的实例重叠，请更换开始日期")
    changes = []
    for i, (row, task) in enumerate(candidates):
        meta = task["recurringSeries"]
        updated = {
            **task,
            **patch,
            "scheduledDay": dates[i] if dates else task["scheduledDay"],
            "recurringSeries": {
                **meta,
                "version": version,
                "rule": rule.model_dump() if dates else meta["rule"],
            },
        }
        changes.append({"id": row.id, "expectedRevision": row.revision, "record": updated})
    snapshot = canonical_signature(
        {
            "user": uid,
            "series": series_id,
            "date": today,
            "scope": body.scope,
            "anchor": body.anchor,
            "states": states,
            "changes": changes,
        }
    )
    plan = {
        "version": version,
        "snapshot": snapshot,
        "protected": len(ids) - len(changes),
        "changes": [
            {"id": c["id"], "from": task["scheduledDay"], "to": c["record"]["scheduledDay"]}
            for c, (_, task) in zip(changes, candidates, strict=True)
        ],
    }
    return plan, changes


def apply_edit(db, uid, series_id, body):
    if not body.confirmed:
        raise ApiError(400, 40004, "请确认预览中的变更")

    def build():
        plan, changes = plan_edit(db, uid, series_id, body)
        if plan["snapshot"] != body.snapshot:
            raise ApiError(409, 40902, "范围、进度或版本已经变化，请重新预览")
        return changes

    command = {
        "operationId": edit_prefix(series_id) + body.operation_id,
        "series_edit": body.model_dump(exclude_unset=True),
    }
    result = execute_commands(db, uid, command, build_changes=build)
    return receipt(series_id, result)


class Window(Input):
    count: int = Field(ge=1, le=MAX_DATES)


class ConfirmWindow(Window):
    operation_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{12,32}$")
    snapshot: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirmed: bool


def roll_prefix(series_id):
    return f"{PREFIX}roll:{series_id}:"


def next_version(db, uid, series_id):
    return 2 + db.scalar(
        select(func.count())
        .select_from(LearningOperation)
        .where(
            LearningOperation.user_id == uid,
            (
                LearningOperation.operation_id.startswith(edit_prefix(series_id), autoescape=True)
                | LearningOperation.operation_id.startswith(roll_prefix(series_id), autoescape=True)
            ),
        )
    )


def members(db, uid, series_id):
    ids = lookup(db, uid, series_id)["task_ids"]
    # 已删除的原始实例仍占据发生日期。按原始日排序，不按后续改排日排序。
    for text in db.scalars(
        select(LearningOperation.result).where(
            LearningOperation.user_id == uid,
            LearningOperation.operation_id.startswith(roll_prefix(series_id), autoescape=True),
        )
    ):
        ids.extend(change["id"] for change in json.loads(text)["changed"])
    return sorted(ids)


def plan_window(db, uid, series_id, count):
    ids = members(db, uid, series_id)
    rows = db.execute(
        select(LearningRecord.id, LearningRecord.body, LearningRecord.revision).where(
            LearningRecord.user_id == uid, LearningRecord.id.in_(ids), LearningRecord.deleted == 0
        )
    )
    # 只续排已保存的最新常规任务。不能把单次改动、完成或计时事实复制给下一批。
    source = None
    today = (utcnow() + timedelta(hours=8)).date()
    last = max(day(ids[-1][-10:]), today - timedelta(days=1))
    for key, text, revision in rows:
        item = json.loads(text)
        meta = item.get("recurringSeries") or {}
        if meta.get("id") != series_id or meta.get("zone") != ZONE:
            raise ApiError(409, 40902, "重复任务的来源无法核对")
        if item.get("scheduledDay"):
            last = max(last, day(item["scheduledDay"]))
        if not meta["exception"] and (not source or (meta["version"], key) > source[:2]):
            source = meta["version"], key, revision, item
    if not source:
        raise ApiError(409, 40902, "缺少可核对的常规实例，不能从单次例外续排")
    _, key, revision, item = source
    rule = Rule.model_validate(item["recurringSeries"]["rule"]).model_copy(
        update={"count": count, "until": None}
    )
    dates = occurrences(rule, after=last)
    task = Task.model_validate({k: item[k] for k in Task.model_fields if k in item}).model_dump()
    plan = {
        "version": next_version(db, uid, series_id),
        "dates": dates,
        "task": task,
        "rule": rule.model_copy(update={"start": dates[0]}).model_dump(),
    }
    plan["snapshot"] = canonical_signature(
        {"user": uid, "series": series_id, "key": key, "revision": revision, "plan": plan}
    )
    return plan


def roll(db, uid, series_id, body):
    if not body.confirmed:
        raise ApiError(400, 40004, "请确认续排日期")

    def build():
        plan = plan_window(db, uid, series_id, body.count)
        if plan["snapshot"] != body.snapshot:
            raise ApiError(409, 40902, "系列或排期已变化，请重新预览")
        return materialize_dates(
            series_id,
            plan["dates"],
            plan["task"],
            Rule.model_validate(plan["rule"]),
            plan["version"],
        )

    command = {
        "operationId": roll_prefix(series_id) + body.operation_id,
        "series": body.model_dump(),
    }
    return receipt(series_id, execute_commands(db, uid, command, build_changes=build))
