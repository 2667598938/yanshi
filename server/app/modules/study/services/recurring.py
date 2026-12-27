"""PLAN-D05。只生成用户预览并确认的有限日期集合，固定学习日，不派生完成或计时事实。"""

import json
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.errors import ApiError
from app.models import LearningOperation
from app.modules.study.services import repetition
from app.modules.sync.services.sync import execute_commands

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


def occurrences(rule):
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
    cursor = start
    dates = []
    # 每次仅预览一个有上限的窗口。按起始日所在的周一分组，月末不存在则跳过。
    while end is None or cursor <= end:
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
        for c in result["changed"]
    ):
        raise ApiError(404, 40401, "没有重复任务回执")
    return receipt(series_id, result)


def confirm(db, uid, body):
    def materialize():
        dates = occurrences(body.rule)
        if dates != body.dates:
            raise ApiError(409, 40902, "日期与预览不一致，请重新预览")
        now = repetition.now_ms()
        changes = []
        for dt in dates:
            key = body.series_id + ":" + dt + "@" + ZONE
            task_id = "task_occ_" + body.series_id + "_" + dt
            task = {
                **body.task.model_dump(),
                "id": task_id,
                "type": "task",
                "scheduledDay": dt,
                "originalScheduledDay": dt,
                "dueDate": "",
                "done": 0,
                "doneAt": None,
                "createdAt": now,
                "recurringSeries": {
                    "id": body.series_id,
                    "version": 1,
                    "zone": ZONE,
                    "occurrenceKey": key,
                    "rule": body.rule.model_dump(),
                    "exception": False,
                },
            }
            changes.append({"id": task_id, "expectedRevision": 0, "record": task})
        return changes

    command = {"operationId": PREFIX + body.series_id, "series": body.model_dump()}
    result = execute_commands(db, uid, command, build_changes=materialize)
    return receipt(body.series_id, result)
