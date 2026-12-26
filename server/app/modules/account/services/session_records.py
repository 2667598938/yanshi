"""Validated session projection and conservative interval conflict detection."""

import json

from sqlalchemy import func, select

from app.models import LearningChange, LearningRecord, SessionFact
from app.models.v3 import FocusReview, StarEvent
from app.modules.account.schemas.session import normalize_session


def display_record(db, uid, record, facts=None):
    if not record or record.get("type") != "session":
        return record
    try:
        clean = normalize_session(record)
    except (ValueError, TypeError, OverflowError):
        return {
            **record,
            "actualSec": 0,
            "validation_issue": "历史计时缺少合法起止时间，暂不计入统计",
            "conflict_flag": True,
        }
    fact = db.get(SessionFact, (uid, record["id"])) if facts is None else facts.get(record["id"])
    if fact and fact.conflict:
        clean.update(conflict_flag=True, conflict_duration_sec=clean["actualSec"], actualSec=0)
    else:
        clean["conflict_flag"] = False
    return clean


def refresh_facts(db, uid, primary_ids=()):
    rows = db.scalars(
        select(LearningRecord)
        .where(LearningRecord.user_id == uid, LearningRecord.deleted == 0)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    sessions = {r.id: r for r in rows if json.loads(r.body).get("type") == "session"}
    facts = {
        f.record_id: f
        for f in db.scalars(
            select(SessionFact)
            .where(SessionFact.user_id == uid)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
    }
    previous = {key: bool(f.conflict) for key, f in facts.items()}
    valid = []
    for key, row in sessions.items():
        try:
            record = normalize_session(json.loads(row.body))
        except (ValueError, TypeError, OverflowError):
            continue
        f = facts.get(key)
        if not f:
            f = SessionFact(user_id=uid, record_id=key)
            db.add(f)
        f.started_at = record["startedAt"]
        f.ended_at = record["endedAt"]
        f.actual_sec = record["actualSec"]
        f.study_date = record["date"]
        f.conflict = False
        valid.append(f)
    ids = {f.record_id for f in valid}
    for key, f in facts.items():
        if key not in ids:
            db.delete(f)
    # Half-open intervals; adjacent intervals and zero effective durations do not conflict.
    component = []
    end = 0

    def flag():
        if len(component) > 1:
            for item in component:
                item.conflict = True

    for f in sorted(
        (f for f in valid if f.actual_sec > 0 and f.ended_at > f.started_at),
        key=lambda f: (f.started_at, f.record_id),
    ):
        if component and f.started_at >= end:
            flag()
            component = []
            end = 0
        component.append(f)
        end = max(end, f.ended_at)
    flag()
    for f in valid:
        if bool(f.conflict) != previous.get(f.record_id, False) and f.record_id not in primary_ids:
            row = sessions[f.record_id]
            row.revision += 1
            db.add(
                LearningChange(
                    user_id=uid,
                    record_id=row.id,
                    revision=row.revision,
                    record_type="session",
                )
            )
    # v3 星光：有效专注会话（实际时长 >= 25 分钟、非冲突）首次落库时发星光。
    # refresh_facts 只在同步写入时调用；历史会话在下一次同步时一次性补发
    # （每会话一次，(user, source, ref) 唯一去重）。
    from app.modules.study.services.stars import FOCUS_MIN_SECONDS, award_stars

    # 一次取回奖励与复盘，避免每次上传按整个学习历史逐条查询。
    existing = set(
        db.execute(
            select(StarEvent.source, StarEvent.ref).where(
                StarEvent.user_id == uid,
                StarEvent.source.in_(["focus", "review"]),
            )
        )
    )
    reviews = dict(
        db.execute(
            select(FocusReview.session_id, func.min(FocusReview.id))
            .where(
                FocusReview.user_id == uid,
                FocusReview.session_id.is_not(None),
            )
            .group_by(FocusReview.session_id)
        ).all()
    )
    for f in valid:
        if f.conflict or f.actual_sec <= 0:
            continue
        if f.actual_sec >= FOCUS_MIN_SECONDS and ("focus", f.record_id) not in existing:
            award_stars(db, uid, "focus", f.record_id)
        review_id = reviews.get(f.record_id)
        if review_id and ("review", str(review_id)) not in existing:
            award_stars(db, uid, "review", str(review_id))
    db.flush()


def display_records(db, uid, records):
    """One fact lookup per snapshot/change page, rather than per session."""
    ids = [r["id"] for r in records if r and r.get("type") == "session"]
    facts = (
        {
            f.record_id: f
            for f in db.scalars(
                select(SessionFact).where(
                    SessionFact.user_id == uid, SessionFact.record_id.in_(ids)
                )
            ).all()
        }
        if ids
        else {}
    )
    return [display_record(db, uid, r, facts) for r in records]
