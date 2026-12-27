"""Recompute the same optional seven-day plan at preview and at commit time."""

import json
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from uuid import uuid4

from sqlalchemy import and_, select

from app.errors import ApiError
from app.models import LearningRecord, SessionFact
from app.modules.study.services import repetition
from app.modules.study.services.assessment import assessment
from app.modules.study.services.records import record_type, task_day
from app.modules.sync.services.sync import canonical_signature, execute_commands


def _priorities(report, targets, names):
    groups = {(row["subject_id"], row["total_score"]): row for row in report["scores"]}
    points = defaultdict(list)
    for point in report["weak_points"]:
        points[point["subject_id"]].append(point)
    subjects = []
    for target in targets:
        sid = target.id
        if not names.get(sid):
            raise ApiError(409, 40902, "报考科目已归档或不存在，请重新保存目标")
        evidence = points[sid]
        due = sum(item["due"] for item in evidence)
        missed = sum(item["forgotten"] for item in evidence)
        gap = groups.get((sid, target.total), {}).get("gap")
        weight = 1 + min(2, (due + missed) / 2) + 3 * (gap or 0) / target.total
        subjects.append(
            {
                "id": sid,
                "name": names[sid],
                "due": due,
                "forgotten": missed,
                "topic": evidence[0]["chapter"] if evidence else "",
                "gap": gap,
                "weight": weight,
                "total": target.total,
                "target": target.target,
            }
        )
    return subjects


def _workload(db, uid, today):
    spent, by_task = 0, defaultdict(int)
    # Count only server-validated non-conflicting facts, never client actualSec.
    for fact, raw in db.execute(
        select(SessionFact, LearningRecord.body)
        .join(
            LearningRecord,
            and_(
                LearningRecord.user_id == SessionFact.user_id,
                LearningRecord.id == SessionFact.record_id,
            ),
        )
        .where(
            SessionFact.user_id == uid, SessionFact.conflict.is_(False), LearningRecord.deleted == 0
        )
    ):
        if fact.study_date == today:
            spent += fact.actual_sec
        # 跨科或失去关联的专注仍计入当日投入，不能冲抵其他科目的任务预算。
        record = json.loads(raw)
        task_id, subject = record.get("taskId"), record.get("subjectId")
        if isinstance(task_id, str) and isinstance(subject, str) and subject:
            by_task[(task_id, subject)] += fact.actual_sec
    return (spent + 59) // 60, by_task


def _proposal(s, day, minutes, sprint, today):
    topic = s["topic"]
    if today and s["due"]:
        action = "重做到期错题"
    elif topic:
        action = "回顾薄弱点"
    elif sprint:
        action = "考前回顾"
    else:
        action = "限时练习"
    if topic:
        criteria = f"独立重做「{topic}」相关题目，说明失分原因并写出检查步骤。"
    elif sprint:
        criteria = "合上资料重述核心框架，查漏补缺，标记仍不确定的内容。"
    else:
        criteria = "完成一组真题并核对答案，把有疑问的题目收录进错题本。"
    return {
        "subjectId": s["id"],
        "scheduledDay": day,
        "title": s["name"] + " · " + action,
        "estimatedMin": minutes,
        "phase": "sprint" if sprint else "intensive",
        "acceptCriteria": criteria,
    }


def _explain_coverage(subjects, days, booked, blocked):
    """Project the existing allocation without re-ranking or changing the preview signature."""
    for subject in subjects:
        subject["suggested_minutes"] = 0
        subject["coverage"] = []
    for day in days:
        key = day["date"]
        existing = {task.get("subjectId") for task in booked[key]}
        suggestions = {item["subjectId"]: item["estimatedMin"] for item in day["items"]}
        remaining = day["free"] - sum(suggestions.values())
        for subject in subjects:
            sid = subject["id"]
            minutes = suggestions.get(sid, 0)
            if minutes:
                reason = "suggested"
            elif sid in existing:
                reason = "existing_task"
            elif (key, sid) in blocked:
                reason = "original_slot"
            elif remaining < 5:
                reason = "insufficient_time"
            else:
                reason = "daily_limit"
            subject["suggested_minutes"] += minutes
            subject["coverage"].append({"date": key, "reason": reason, "minutes": minutes})


def preview(db, user, now):
    day = datetime.fromtimestamp(now / 1000, repetition.CN).date()
    today = day.isoformat()
    exam = date.fromisoformat(user.exam_date) if user.exam_date else None
    if exam and day >= exam:
        raise ApiError(409, 40902, "已到考试日，请确认考试日期")
    report, prefs, names = assessment(db, user, now)
    if not report["school_matches"]:
        raise ApiError(409, 40902, "目标院校已变化或不可见，请核对后重新保存备考目标")
    if not prefs.examPlan.subjects or not prefs.planningBudgetMin:
        raise ApiError(400, 40004, "请先保存科目目标与每天可用时间")
    block, budget = prefs.focusMin, prefs.planningBudgetMin
    subjects = _priorities(report, prefs.examPlan.subjects, names)
    spent, by_task = _workload(db, user.id, today)
    midnight = datetime.combine(day + timedelta(days=1), time.min, repetition.CN)
    left = (int(midnight.timestamp() * 1000) - now) // 60000
    booked, blocked, versions = defaultdict(list), set(), []
    for row in db.scalars(
        select(LearningRecord).where(
            LearningRecord.user_id == user.id,
            LearningRecord.deleted == 0,
            record_type(db) == "task",
        )
    ):
        task = json.loads(row.body)
        planned = task_day(task)
        if planned:
            booked[planned].append(task)
        if task.get("weeklyPractice"):
            blocked.add((task.get("originalScheduledDay"), task.get("subjectId")))
        versions.append((row.id, row.revision))

    days, allocated = [], defaultdict(int)
    for offset in range(7):
        current = day + timedelta(days=offset)
        if exam and current >= exam:
            break
        key = current.isoformat()
        reserved, unestimated = 0, 0
        for task in booked[key]:
            sid = task.get("subjectId")
            blocked.add((key, sid))
            estimate = task.get("estimatedMin") or block
            allocated[sid] += estimate
            if not task.get("done"):
                if task.get("estimatedMin"):
                    reserved += max(0, estimate - by_task[(task["id"], sid)] // 60)
                else:
                    reserved += block
                    unestimated += 1
        capacity = min(budget - spent, left) if offset == 0 else budget
        free = max(0, capacity - reserved)
        items = []
        days.append(
            {
                "date": key,
                "reserved": reserved,
                "unknown": unestimated,
                "free": free,
                "items": items,
            }
        )
        eligible = [s for s in subjects if (key, s["id"]) not in blocked]
        eligible.sort(key=lambda s: (allocated[s["id"]] + block) / s["weight"])
        for s in eligible[:3]:
            if free < 5:
                break
            minutes = min(block, free)
            sprint = bool(exam and (exam - current).days <= 14)
            items.append(_proposal(s, key, minutes, sprint, offset == 0))
            allocated[s["id"]] += minutes
            free -= minutes

    result = {
        "date": today,
        "exam_date": user.exam_date or "",
        "budget": budget,
        "spent": spent,
        "school_key": prefs.examPlan.schoolKey,
        "major": prefs.examPlan.major,
        "subjects": subjects,
        "days": days,
    }
    result["snapshot"] = canonical_signature(
        {"owner": user.id, "plan": result, "tasks": sorted(versions), "block": block}
    )
    _explain_coverage(subjects, days, booked, blocked)
    return result


def confirm(db, user, body):
    def selected_changes():
        db.refresh(user)
        now = repetition.now_ms()
        plan = preview(db, user, now)
        if plan["snapshot"] != body.snapshot:
            raise ApiError(409, 40902, "备考计划已变化，请重新预览")
        proposals = [item for day in plan["days"] for item in day["items"]]
        if len(set(body.indexes)) != len(body.indexes) or max(body.indexes) >= len(proposals):
            raise ApiError(400, 40004, "选项重复或超出预览范围")
        changes = []
        for index in sorted(body.indexes):
            item = proposals[index]
            rid = "task_" + uuid4().hex
            task = {
                **item,
                "id": rid,
                "type": "task",
                "weeklyPractice": True,
                "originalScheduledDay": item["scheduledDay"],
                "dueDate": "",
                "done": 0,
                "doneAt": None,
                "createdAt": now,
            }
            changes.append({"id": rid, "expectedRevision": 0, "record": task})
        return changes

    command = {"operationId": "week:" + body.operation_id, "weekly": body.model_dump()}
    return execute_commands(db, user.id, command, build_changes=selected_changes)


def conflicting_slots(db, uid, created):
    """锁内按账号合读一次。既有周任务移到别日后仍占用原排期。"""
    occupied = set()
    for rid, body in db.execute(
        select(LearningRecord.id, LearningRecord.body).where(
            LearningRecord.user_id == uid,
            LearningRecord.deleted == 0,
            record_type(db) == "task",
        )
    ):
        if rid in created:
            continue
        task = json.loads(body)
        subject = task.get("subjectId")
        occupied.add((task_day(task), subject))
        if task.get("weeklyPractice"):
            occupied.add((task.get("originalScheduledDay"), subject))
    conflicts = []
    for rid, task in created.items():
        subject = task.get("subjectId")
        dates = (task.get("originalScheduledDay"), task_day(task))
        for day in dates:
            if day and (day, subject) in occupied:
                conflicts.append({"id": rid, "record": None, "revision": 0, "weekly_slot": day})
                break
        else:
            occupied.update((day, subject) for day in dates if day)
    return conflicts
