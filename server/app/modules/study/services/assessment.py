"""Owner-only exam evidence. Never average scores across subjects or scales."""

import json
import re
from collections import Counter, defaultdict
from datetime import UTC

from sqlalchemy import select

from app.errors import ApiError
from app.models import LearningRecord, School, SessionFact
from app.models.v3 import PaperScore
from app.modules.schools.services.schools import visible_schools
from app.modules.study.services.records import record_type, subject_catalog
from app.modules.study.services.repetition import due_ms
from app.modules.sync.schemas.sync import LearningPreferences


def mock_minutes(db, uid, body):
    key = body.mock_session_id
    row = db.get(LearningRecord, (uid, key))
    fact = db.get(SessionFact, (uid, key))
    if not row or row.deleted or not fact:
        raise ApiError(404, 40401, "本人模考记录不存在，请先同步")
    value = json.loads(row.body)
    if fact.conflict or fact.actual_sec <= 0 or value.get("status") != "done":
        raise ApiError(409, 40902, "请先完成模考并处理专注时间冲突")
    if value.get("mode") != "timer" or value.get("plannedMin") != 180:
        raise ApiError(400, 40004, "只能关联三小时模考计时")
    matches = [s["id"] for s in subject_catalog(db, uid) if s["name"] == body.subject]
    if matches != [value.get("subjectId")]:
        raise ApiError(400, 40004, "科目不匹配或存在同名科目")
    title = str(value.get("learningContent") or "").strip()
    match = re.fullmatch(r"(\d{4}) 年真题模考", title)
    if match and int(match[1]) != body.year:
        raise ApiError(400, 40004, "模考年份与试卷不符")
    if (
        db.scalar(
            select(PaperScore.id).where(
                PaperScore.user_id == uid, PaperScore.mock_session_id == key
            )
        )
        is not None
    ):
        raise ApiError(409, 40902, "该次模考已录分")
    return max(1, (fact.actual_sec + 30) // 60)


def preferences(db, user):
    row = db.get(LearningRecord, (user.id, "learning-settings"), populate_existing=True)
    data = json.loads(row.body) if row and not row.deleted else {}
    prefs = LearningPreferences.model_validate(
        data.get("value") if data.get("type") == "preferences" else {}
    )
    school = user.target_school or ""
    matches = prefs.examPlan.schoolKey == school
    if school and matches:
        matches = db.scalar(visible_schools(user.id).where(School.key == school)) is not None
    return prefs, matches


def _point():
    return {"open": 0, "due": 0, "forgotten": 0, "paper_count": 0, "latest_paper_id": None}


def _retest_status(group, subject_counts, paper_counts, first_attempt):
    paper = group["subject"], group["latest_year"]
    if not group["total_score"]:
        return "missing_total_score"
    if group["previous_attempt"] is not None:
        return "available"
    if subject_counts[group["subject"]] == 1:
        return "single_attempt"
    if paper_counts[paper] == 1:
        return "different_year"
    if first_attempt[paper] >= group["latest_attempt"]:
        return "no_lower_attempt"
    return "different_scale"


def assessment(db, user, now, *, evidence_offset=0, evidence_limit=0):
    prefs, school_matches = preferences(db, user)
    catalog = subject_catalog(db, user.id)
    counts = Counter(row["name"] for row in catalog)
    names = {row["id"]: row["name"] for row in catalog}
    ids = {name: sid for sid, name in names.items() if counts[name] == 1}
    targets = {(s.id, s.total): s.target for s in prefs.examPlan.subjects} if school_matches else {}
    points = defaultdict(_point)
    mastered = {}
    end = evidence_offset + evidence_limit
    mistakes = select(LearningRecord.id, LearningRecord.body, LearningRecord.updated_at).where(
        LearningRecord.user_id == user.id,
        LearningRecord.deleted == 0,
        record_type(db) == "mistake",
    )
    if evidence_limit:
        mistakes = mistakes.order_by(LearningRecord.id)
    for rid, raw, saved in db.execute(mistakes.execution_options(yield_per=250)):
        row = json.loads(raw)
        sid = str(row.get("subjectId") or "other")[:100]
        chapter = str(row.get("chapter") or "").strip()[:100] or "未分章节"
        key = sid, chapter
        history = row.get("history")
        last = (
            history[-1]
            if isinstance(history, list) and history and isinstance(history[-1], dict)
            else {}
        )
        if row.get("mastered"):
            stamp = last.get("at") or row.get("updatedAt")
            # Legacy imports without a review time must not suppress all future papers.
            if type(stamp) is not int or stamp <= 0:
                stamp = int(saved.replace(tzinfo=UTC).timestamp() * 1000)
            mastered[key] = max(mastered.get(key, 0), stamp)
            continue
        point = points[key]
        at = due_ms(row)
        due = at is not None and at <= now
        forgotten = last.get("remembered") is False
        if evidence_offset <= point["open"] < end:
            point.setdefault("mistakes", []).append({"id": rid, "due": due, "forgotten": forgotten})
        point["open"] += 1
        point["due"] += int(due)
        point["forgotten"] += int(forgotten)

    groups = {}
    subject_counts, paper_counts, first_attempt = Counter(), Counter(), {}
    papers = db.scalars(
        select(PaperScore)
        .where(PaperScore.user_id == user.id)
        .order_by(PaperScore.id.desc())
        .execution_options(yield_per=250)
    )
    for row in papers:
        paper = row.subject, row.year
        subject_counts[row.subject] += 1
        paper_counts[paper] += 1
        first_attempt[paper] = min(first_attempt.get(paper, row.attempt), row.attempt)
        sid = ids.get(row.subject)
        scale = row.total_score
        target = targets.get((sid, scale))
        key = row.subject, scale
        if key not in groups:
            groups[key] = {
                "subject": row.subject,
                "subject_id": sid,
                "total_score": scale,
                "attempts": 0,
                "latest_id": row.id,
                "latest_score": row.score,
                "latest_year": row.year,
                "latest_attempt": row.attempt,
                "latest_error": row.error_reason,
                "latest_percent": round(row.score * 100 / scale, 2) if scale else None,
                "target": target,
                "gap": round(max(0, target - row.score), 2) if target else None,
                "previous_attempt": None,
                "retest_delta": None,
                "retest": {"previous_id": None, "comparable_attempts": 0},
                "sum": 0.0,
            }
        group = groups[key]
        group["attempts"] += 1
        group["sum"] += row.score
        # Compare the latest entry to the nearest earlier attempt on that exact paper.
        if scale and row.year == group["latest_year"] and row.attempt < group["latest_attempt"]:
            group["retest"]["comparable_attempts"] += 1
            if (group["previous_attempt"] or 0) < row.attempt:
                group["retest"]["previous_id"] = row.id
                group["previous_attempt"] = row.attempt
                group["retest_delta"] = round(group["latest_score"] - row.score, 2)
        if sid and row.weak_point:
            point_key = sid, row.weak_point.strip()
            stamp = int(row.created_at.replace(tzinfo=UTC).timestamp() * 1000)
            if stamp <= mastered.get(point_key, 0):
                continue
            point = points[point_key]
            if evidence_offset <= point["paper_count"] < end:
                point.setdefault("paper_ids", []).append(row.id)
            point["paper_count"] += 1
            point["latest_paper_id"] = point["latest_paper_id"] or row.id

    for group in groups.values():
        reason = _retest_status(group, subject_counts, paper_counts, first_attempt)
        group["retest"].update(available=reason == "available", reason=reason)
        total = group.pop("sum")
        group["average_score"] = (
            round(total / group["attempts"], 2) if group["total_score"] else None
        )
    if evidence_limit:
        for point in points.values():
            point["evidence"] = {
                "mistakes": point.pop("mistakes", []),
                "paper_ids": point.pop("paper_ids", []),
                "mistakes_has_more": point["open"] > end,
                "papers_has_more": point["paper_count"] > end,
            }
    feedback = [
        {
            "subject_id": sid,
            "subject": names.get(sid),
            "chapter": chapter,
            "action": "重做到期错题"
            if p["due"]
            else "回顾上次未记住的内容"
            if p["forgotten"]
            else "按间隔复习"
            if p["open"]
            else "核对真题失分原因",
            **p,
        }
        for (sid, chapter), p in points.items()
    ]
    feedback.sort(
        key=lambda p: (
            -p["due"],
            -p["forgotten"],
            -p["open"],
            -p["paper_count"],
            -(p["latest_paper_id"] or 0),
            p["subject_id"],
            p["chapter"],
        )
    )
    return (
        {
            "school_matches": school_matches,
            "scores": list(groups.values()),
            "weak_points": feedback,
        },
        prefs,
        names,
    )
