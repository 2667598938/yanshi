"""Viewer-specific room projections. A grant belongs to exactly one membership."""

import json
from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, uuid4, uuid5

from sqlalchemy import delete, select, tuple_

from ..errors import ApiError
from ..models import LearningRecord, RoomFocusInterval, RoomMember, SessionFact
from ..serializers import iso


def confirmed(member):
    return bool(member and member.sharing_confirmed and member.share_revision)


def options(member, now):
    if not confirmed(member) or not member.share_until or member.share_until <= now:
        return {}
    return json.loads(member.share_options)


def _revision(member, now):
    # Expiry changes the editable snapshot without making GET mutate the membership.
    if member.share_until and member.share_until <= now:
        return uuid5(NAMESPACE_URL, f"room-sharing:expired:{member.share_revision}").hex
    return member.share_revision


def settings(member, now):
    if not confirmed(member):
        return None
    grant = options(member, now)
    return {
        "revision": _revision(member, now),
        "fields": grant.get("fields", []),
        "until": iso(member.share_until) if grant else None,
        "history_from": grant.get("history_from"),
        "history_to": grant.get("history_to"),
    }


def replace_grant(db, member, payload, now, today):
    if not confirmed(member) or _revision(member, now) != payload.revision:
        raise ApiError(409, 40901, "共享设置已改变，请刷新后重新选择")
    first, last = payload.history_from, payload.history_to
    grant = {"fields": sorted(payload.fields)}
    if "history" in payload.fields:
        if not first or not last or first > last or last.isoformat() > today:
            raise ApiError(400, 40001, "请选择截至今天的有效历史日期范围")
        grant.update(history_from=first.isoformat(), history_to=last.isoformat())
    elif first or last:
        raise ApiError(400, 40001, "未选择历史汇总，请清空日期范围")
    if "ranking" not in payload.fields or "ranking" not in options(member, now).get("fields", []):
        db.execute(delete(RoomFocusInterval).where(RoomFocusInterval.member_id == member.id))
    member.share_revision = uuid4().hex
    member.share_options = json.dumps(grant) if payload.fields else "{}"
    member.share_until = now + timedelta(days=payload.days) if payload.fields else None
    return settings(member, now)


def task_titles(db, requests):
    """Resolve only currently referenced non-deleted tasks, never another owner's row."""
    if not requests:
        return {}
    rows = db.scalars(
        select(LearningRecord).where(
            tuple_(LearningRecord.user_id, LearningRecord.id).in_(requests.items()),
            LearningRecord.deleted == 0,
            LearningRecord.kind_expression(db) == "task",
        )
    )
    result = {}
    for row in rows:
        title = json.loads(row.body).get("title")
        if isinstance(title, str):
            result[row.user_id] = title
    return result


def record_interval(db, member, session_id, previous, now, elapsed):
    """Join consecutive confirmed samples only. Never fill a pause or a disconnect."""
    end = int(now.replace(tzinfo=UTC).timestamp() * 1000)
    start = max(int(previous.replace(tzinfo=UTC).timestamp() * 1000), end - elapsed * 1000)
    if end <= start:
        return
    last = db.scalar(
        select(RoomFocusInterval)
        .where(RoomFocusInterval.member_id == member.id, RoomFocusInterval.session_id == session_id)
        .order_by(RoomFocusInterval.start_ms.desc())
        .limit(1)
    )
    if last and last.end_ms >= start:
        last.end_ms = max(last.end_ms, end)
    else:
        db.add(
            RoomFocusInterval(
                member_id=member.id, session_id=session_id, start_ms=start, end_ms=end
            )
        )


def room_ranking(db, member_ids, today, monday, zone):
    """Intersect room presence, validated learning and period. No personal totals."""
    boards = {"today": [], "week": [], "all": []}
    if not member_ids:
        return boards
    interval = RoomFocusInterval
    fact = SessionFact
    periods = {
        "today": int(datetime.fromisoformat(today).replace(tzinfo=zone).timestamp() * 1000),
        "week": int(datetime.fromisoformat(monday).replace(tzinfo=zone).timestamp() * 1000),
        "all": 0,
    }
    rows = db.execute(
        select(
            RoomMember.user_id,
            interval.session_id,
            interval.start_ms,
            interval.end_ms,
            fact.started_at,
            fact.ended_at,
            fact.actual_sec,
        )
        .join_from(interval, RoomMember, RoomMember.id == interval.member_id)
        .join(fact, (fact.user_id == RoomMember.user_id) & (fact.record_id == interval.session_id))
        .join(
            LearningRecord,
            (LearningRecord.user_id == fact.user_id) & (LearningRecord.id == fact.record_id),
        )
        .where(
            interval.member_id.in_(member_ids),
            fact.conflict.is_(False),
            LearningRecord.deleted == 0,
        )
        .order_by(interval.member_id, interval.session_id, interval.start_ms)
    )
    totals = {}
    previous = None
    for uid, session, left, right, start, end, seconds in rows:
        if previous != (uid, session):
            previous = (uid, session)
            remaining = seconds * 1000
        left = max(start, left)
        right = min(end, right, left + remaining)
        if right <= left:
            continue
        remaining -= right - left
        by_period = totals.setdefault(uid, dict.fromkeys(boards, 0))
        for key, cutoff in periods.items():
            by_period[key] += max(0, right - max(left, cutoff))
    for key, board in boards.items():
        for uid, values in totals.items():
            if values[key] >= 1000:
                board.append({"user_id": uid, "sec": values[key] // 1000})
        board.sort(key=lambda item: (-item["sec"], item["user_id"]))
    return boards
