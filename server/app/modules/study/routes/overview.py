import json

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.deps import get_current_user, get_db
from app.errors import ApiError, ok
from app.infra.services.write_guard import account_write
from app.models import LearningChange, LearningRecord, SessionFact
from app.models.v3 import (
    ClozeCard,
    PaperScore,
)
from app.modules.study.routes.checkins import _streak_days
from app.modules.study.routes.study_records import _task_records, _today, _tomorrow
from app.modules.study.services.stars import star_balance
from app.time import utcnow

router = APIRouter()


# ---------------------------------------------------------------- 任务结转 / 总览板


class RolloverSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    task_ids: list[str] = Field(min_length=1, max_length=2000)


@router.post("/tasks/rollover")
def rollover_tasks(
    selection: RolloverSelection | None = None, user=Depends(get_current_user), db=Depends(get_db)
):
    """把未完成的今日任务结转到明日。

    任务存在 LearningRecord JSON 里（无独立 tasks 表、无日期列），
    已排期的任务只改执行日并保留截止日；旧任务仍按截止日顺延。
    """
    moved = []
    with account_write(db, user.id):
        today = _today()
        tomorrow = _tomorrow(today)
        if selection is not None and selection.date != today:
            raise ApiError(409, 40901, "日期已变化，请刷新今日计划后重试")
        selected = set(selection.task_ids) if selection is not None else None
        for record, body in _task_records(db, user.id):
            if selected is not None and record.id not in selected:
                continue
            scheduled = body.get("scheduledDay")
            if (scheduled or body.get("dueDate")) == today and not body.get("done"):
                if scheduled:
                    body["originalScheduledDay"] = body.get("originalScheduledDay") or scheduled
                    body["scheduledDay"] = tomorrow
                else:
                    body["dueDate"] = tomorrow
                record.body = json.dumps(body, ensure_ascii=False)
                record.revision += 1
                record.updated_at = utcnow()
                db.add(
                    LearningChange(
                        user_id=user.id,
                        record_id=record.id,
                        revision=record.revision,
                        record_type="task",
                    )
                )
                moved.append(record.id)
        db.commit()
        return ok({"date": today, "to": tomorrow, "moved": len(moved), "task_ids": moved})


@router.get("/overview")
def get_overview(user=Depends(get_current_user), db=Depends(get_db)):
    today = _today()
    tasks = [
        b
        for _, b in _task_records(db, user.id)
        if (b.get("scheduledDay") or b.get("dueDate")) == today
    ]
    focus_seconds = db.scalar(
        select(func.coalesce(func.sum(SessionFact.actual_sec), 0)).where(
            SessionFact.user_id == user.id,
            SessionFact.study_date == today,
            SessionFact.conflict.is_(False),
        )
    )
    mistakes = db.scalar(
        select(func.count())
        .select_from(LearningRecord)
        .where(
            LearningRecord.user_id == user.id,
            LearningRecord.deleted == 0,
            func.json_extract(LearningRecord.body, "$.type") == "mistake",
        )
    )
    streak, _ = _streak_days(db, user.id, today)
    papers = db.scalar(
        select(func.count()).select_from(PaperScore).where(PaperScore.user_id == user.id)
    )
    clozes = db.scalar(
        select(func.count()).select_from(ClozeCard).where(ClozeCard.user_id == user.id)
    )
    done = sum(1 for b in tasks if b.get("done"))
    return ok(
        {
            "date": today,
            "tasks_done": done,
            "tasks_total": len(tasks),
            "focus_minutes_today": int(focus_seconds or 0) // 60,
            "mistakes": int(mistakes or 0),
            "stars": star_balance(db, user.id),
            "streak": streak,
            "papers": int(papers or 0),
            "cloze_cards": int(clozes or 0),
        }
    )
