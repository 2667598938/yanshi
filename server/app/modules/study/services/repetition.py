"""One review occurrence per saved revision. Retain legacy, Beijing-date histories."""

import json
from datetime import UTC, date, datetime, time, timedelta, timezone

from app.errors import ApiError
from app.time import utcnow

CN = timezone(timedelta(hours=8))
INTERVALS = (5, 30, 720, 1440, 2880, 5760, 10080, 21600)
LEGACY_STAGES = (3, 4, 5, 6, 7, 7)


def now_ms():
    return int(utcnow().replace(tzinfo=UTC).timestamp() * 1000)


def due_ms(row):
    if row.get("reviewPaused"):
        return None
    return scheduled_ms(row)


def scheduled_ms(row):
    if row.get("mastered"):
        return None
    value = row.get("nextReviewAt")
    if type(value) is int and 0 < value <= 253402271999999:
        return value
    if isinstance(value, str):
        try:
            day = date.fromisoformat(value)
            return int(datetime.combine(day, time.min, CN).timestamp() * 1000)
        except (ValueError, OverflowError, OSError):
            return None
    return None


def intervals(row):
    policy = row.get("reviewPolicy")
    return policy["minutes"] if policy else INTERVALS


def policy_minutes(kind, minutes=None):
    if kind == "custom":
        if not minutes or sorted(set(minutes)) != minutes or minutes[0] < 1 or minutes[-1] > 525600:
            raise ApiError(400, 40004, "请按递增顺序填写 1 到 525600 的间隔分钟数")
    elif kind in ("fixed", "graded") and minutes is None:
        minutes = list(INTERVALS) if kind == "fixed" else [1440, 4320, 10080, 20160, 43200]
    else:
        raise ApiError(400, 40004, "不支持该策略或间隔")
    return minutes


def restart(row, kind, minutes, at):
    if not (row.get("mastered") or row.get("reviewPaused")):
        raise ApiError(409, 40902, "请先暂停当前复习周期")
    minutes = policy_minutes(kind, minutes)
    previous = row.get("reviewPolicy")
    cycle = previous["cycle"] + 1 if previous else 2
    policy = {"kind": kind, "version": 1, "cycle": cycle, "minutes": minutes}
    due = at + minutes[0] * 60000
    event = {
        "action": "restart",
        "at": at,
        "ordinal": len(row.get("history") or []) + 1,
        "originalDueAt": due,
        "previousDueAt": scheduled_ms(row),
        "dueAt": due,
        "previousPolicy": previous,
        "policy": policy,
        "previousStage": row.get("stage"),
        "previousCompleted": bool(row.get("mastered")),
    }
    return {
        **row,
        "stage": 0,
        "mastered": 0,
        "reviewPaused": False,
        "reviewPolicy": policy,
        "nextReviewAt": due,
        "updatedAt": at,
        "scheduleHistory": [*row.get("scheduleHistory", []), event],
    }


def stage_of(row):
    if row.get("mastered"):
        return len(intervals(row))
    stage = row.get("stage", 0)
    if type(stage) is not int or not 0 <= stage < len(intervals(row)):
        raise ApiError(400, 40004, "错题复习阶段无效")
    if isinstance(row.get("nextReviewAt"), str):
        return LEGACY_STAGES[min(stage, len(LEGACY_STAGES) - 1)]
    return stage


def advance(row, remembered, at):
    due = due_ms(row)
    if due is None or due > at:
        raise ApiError(409, 40902, "错题未到期或已完成，请刷新复习队列")
    previous = stage_of(row)
    stage = previous + 1 if remembered else max(0, previous - 1)
    minutes = intervals(row)
    completed = stage == len(minutes)
    event = {
        "date": datetime.fromtimestamp(at / 1000, CN).date().isoformat(),
        "remembered": remembered,
        "at": at,
        "fromStage": previous,
        "intervalMinutes": minutes[previous],
        **({"cycle": row["reviewPolicy"]["cycle"]} if row.get("reviewPolicy") else {}),
    }
    return {
        **row,
        "stage": stage,
        "mastered": int(completed),
        "nextReviewAt": None if completed else at + minutes[stage] * 60000,
        "history": [*(row.get("history") or []), event],
        "updatedAt": at,
    }


def reschedule(row, action, due_at, at):
    due = scheduled_ms(row)
    paused = row.get("reviewPaused", False)
    if due is None or (action == "resume") != paused:
        raise ApiError(409, 40902, "当前轮次不能执行该操作，请刷新")
    if action == "defer":
        if due_at is None or not max(at, due) < due_at <= 253402271999999:
            raise ApiError(400, 40004, "延期时间应晚于当前时间和原排期")
    elif due_at is not None:
        raise ApiError(400, 40004, "暂停和恢复不能修改到期时间")
    events = row.get("scheduleHistory", [])
    ordinal = len(row.get("history") or []) + 1
    original = due
    if events and events[-1]["ordinal"] == ordinal:
        original = events[-1]["originalDueAt"]
    event = {
        "action": action,
        "at": at,
        "ordinal": ordinal,
        "originalDueAt": original,
        "previousDueAt": due,
        "dueAt": due_at or due,
    }
    return {
        **row,
        "scheduleHistory": [*events, event],
        "reviewPaused": action == "pause",
        "stage": stage_of(row),
        "nextReviewAt": event["dueAt"],
        "updatedAt": at,
    }


def validate_progress(record, old):
    """Validate edits against the saved snapshot, including batched offline answers."""
    missing_policy = "reviewPolicy" in old and "reviewPolicy" not in record
    for key in ("reviewPaused", "scheduleHistory", "reviewPolicy"):
        if key in record and (key not in old or record[key] != old[key]):
            raise ApiError(409, 40902, "请使用排期操作调整复习进度")
        if key in old:
            record[key] = old[key]
    if "history" not in record and old.get("history"):
        record["history"] = old["history"]
    history = record.get("history", [])
    if not isinstance(history, list) or any(not isinstance(e, dict) for e in history):
        raise ApiError(400, 40004, "错题历史无效")
    mastered = record.get("mastered", 0)
    if not isinstance(mastered, int) or mastered not in (0, 1):
        raise ApiError(400, 40004, "错题掌握状态无效")
    if record.get("nextReviewAt") is not None and not mastered and scheduled_ms(record) is None:
        raise ApiError(400, 40004, "错题复习日期无效")
    stage_of(record)
    if not old:
        if (
            not history
            and not mastered
            and record.get("stage") == 0
            and "nextReviewAt" not in record
        ):
            record["nextReviewAt"] = now_ms() + INTERVALS[0] * 60000
        # First sync may be an existing offline notebook. Keep the original snapshot.
        return
    past = old.get("history") or []
    if missing_policy and len(history) > len(past):
        raise ApiError(409, 40902, "复习策略已变化，请同步新周期")
    # Python 中 False 与 0 相等，原回忆记录不能被同值异型字段替换。
    if json.dumps(history[: len(past)], sort_keys=True) != json.dumps(past, sort_keys=True):
        raise ApiError(409, 40902, "不能覆盖已有的复习历史")
    # Old clients can edit the text without resending the schedule or history.
    expected = {**old, "history": []}
    server_time = now_ms()
    at_limit = server_time + 300000
    additions = []
    for event in history[len(past) :]:
        if old.get("reviewPolicy") and event.get("cycle") != old["reviewPolicy"]["cycle"]:
            raise ApiError(409, 40902, "复习轮次已变化，请同步新周期")
        at = event.get("at")
        if (
            type(at) is not int
            or not 0 < at <= at_limit
            or type(event.get("remembered")) is not bool
        ):
            raise ApiError(400, 40004, "复习时间或回答无效")
        # 保留设备小幅时差容忍，但不能凭未来时间提前结算尚未到期的轮次。
        due = due_ms(expected)
        if due is not None and due > server_time:
            raise ApiError(409, 40902, "该轮次在服务端尚未到期，请稍后核对")
        expected = advance(expected, event["remembered"], at)
        additions.append(expected["history"][0])
        expected["history"] = []
    if additions:
        record["history"] = [*past, *additions]
        record["updatedAt"] = additions[-1]["at"]
    migrated = (
        "nextReviewAt" in record
        and isinstance(old.get("nextReviewAt"), str)
        and not isinstance(record.get("nextReviewAt"), str)
    )
    for key in ("stage", "mastered", "nextReviewAt"):
        value = expected.get(key)
        if migrated and not additions:
            value = {
                "stage": stage_of(old),
                "mastered": int(bool(old.get("mastered"))),
                "nextReviewAt": scheduled_ms(old),
            }[key]
        if key in record and record[key] != value:
            raise ApiError(409, 40902, "复习进度与作答记录不一致")
        if key in expected or migrated:
            record[key] = value
