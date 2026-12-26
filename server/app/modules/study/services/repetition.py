"""One review occurrence per saved revision. Retain legacy, Beijing-date histories."""

from datetime import UTC, date, datetime, time, timedelta, timezone

from app.errors import ApiError
from app.time import utcnow

CN = timezone(timedelta(hours=8))
INTERVALS = (5, 30, 720, 1440, 2880, 5760, 10080, 21600)
LEGACY_STAGES = (3, 4, 5, 6, 7, 7)


def now_ms():
    return int(utcnow().replace(tzinfo=UTC).timestamp() * 1000)


def due_ms(row):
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


def stage_of(row):
    if row.get("mastered"):
        return len(INTERVALS)
    stage = row.get("stage", 0)
    if type(stage) is not int or not 0 <= stage < len(INTERVALS):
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
    completed = stage == len(INTERVALS)
    event = {
        "date": datetime.fromtimestamp(at / 1000, CN).date().isoformat(),
        "remembered": remembered,
        "at": at,
        "fromStage": previous,
        "intervalMinutes": INTERVALS[previous],
    }
    return {
        **row,
        "stage": stage,
        "mastered": int(completed),
        "nextReviewAt": None if completed else at + INTERVALS[stage] * 60000,
        "history": [*(row.get("history") or []), event],
        "updatedAt": at,
    }


def validate_progress(record, old):
    """Validate edits against the saved snapshot, including batched offline answers."""
    if "history" not in record and old.get("history"):
        record["history"] = old["history"]
    history = record.get("history", [])
    if not isinstance(history, list) or any(not isinstance(e, dict) for e in history):
        raise ApiError(400, 40004, "错题历史无效")
    mastered = record.get("mastered", 0)
    if not isinstance(mastered, int) or mastered not in (0, 1):
        raise ApiError(400, 40004, "错题掌握状态无效")
    if record.get("nextReviewAt") is not None and not mastered and due_ms(record) is None:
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
    if history[: len(past)] != past:
        raise ApiError(409, 40902, "不能覆盖已有的复习历史")
    # Old clients can edit the text without resending the schedule or history.
    expected = {**old, "history": []}
    at_limit = now_ms() + 300000
    additions = []
    for event in history[len(past) :]:
        at = event.get("at")
        if (
            type(at) is not int
            or not 0 < at <= at_limit
            or type(event.get("remembered")) is not bool
        ):
            raise ApiError(400, 40004, "复习时间或回答无效")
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
                "nextReviewAt": due_ms(old),
            }[key]
        if key in record and record[key] != value:
            raise ApiError(409, 40902, "复习进度与作答记录不一致")
        if key in expected or migrated:
            record[key] = value
