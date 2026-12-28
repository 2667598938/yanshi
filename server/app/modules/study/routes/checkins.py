from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.deps import get_current_user, get_db
from app.errors import ApiError, ok
from app.infra.services.write_guard import account_write
from app.models import SessionFact
from app.models.v3 import (
    Checkin,
    LeavePass,
)
from app.modules.study.routes.study_records import LEAVE_MONTH_LIMIT, _today
from app.modules.study.services.stars import STAR_RULES, award_stars
from app.serializers import iso

router = APIRouter()


# ---------------------------------------------------------------- 请假条 / 打卡 / 连续签到
#
# 连续规则（本批定稿）：
# - 有效天 = 当天有打卡，或有实际时长 > 0 的非冲突专注记录，或用了请假条。
# - 请假日不断签，但不产生新的有效天之外的奖励；连续天数按自然日倒推，
#   遇到无效天即断。
# - 当天还没完成时，连续天数算到昨天（今天不算断，也不算续）。
# - 日期取北京时间，与 SessionFact.study_date 口径一致。


class LeaveInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: str | None = Field(default=None, max_length=10)
    reason: str = Field(default="", max_length=300)


def _valid_days(db, user_id):
    days = {r[0] for r in db.execute(select(Checkin.date).where(Checkin.user_id == user_id)).all()}
    days |= {
        r[0] for r in db.execute(select(LeavePass.date).where(LeavePass.user_id == user_id)).all()
    }
    days |= {
        r[0]
        for r in db.execute(
            select(SessionFact.study_date).where(
                SessionFact.user_id == user_id,
                SessionFact.conflict.is_(False),
                SessionFact.actual_sec > 0,
            )
        ).all()
    }
    return days


def _streak_days(db, user_id, today: str) -> tuple[int, bool]:
    days = _valid_days(db, user_id)
    cursor = date.fromisoformat(today)
    if cursor.isoformat() not in days:
        cursor -= timedelta(days=1)
    streak = 0
    while cursor.isoformat() in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak, today in days


@router.post("/checkin")
def checkin(user=Depends(get_current_user), db=Depends(get_db)):
    today = _today()
    with account_write(db, user.id):
        row = db.scalar(select(Checkin).where(Checkin.user_id == user.id, Checkin.date == today))
        if row is not None:
            return ok({"date": today, "already": True, "stars_awarded": 0})
        db.add(Checkin(user_id=user.id, date=today))
        db.flush()
        award_stars(db, user.id, "checkin", today)
        db.commit()
        return ok({"date": today, "already": False, "stars_awarded": STAR_RULES["checkin"]})


@router.get("/streak")
def get_streak(user=Depends(get_current_user), db=Depends(get_db)):
    today = _today()
    month = today[:7]
    used = db.scalar(
        select(func.count())
        .select_from(LeavePass)
        .where(
            LeavePass.user_id == user.id,
            func.substr(LeavePass.date, 1, 7) == month,
        )
    )
    streak, today_valid = _streak_days(db, user.id, today)
    return ok(
        {
            "date": today,
            "streak": streak,
            "today_valid": today_valid,
            "leave_used": int(used or 0),
            "leave_limit": LEAVE_MONTH_LIMIT,
        }
    )


@router.post("/leave-passes")
def create_leave(body: LeaveInput, user=Depends(get_current_user), db=Depends(get_db)):
    day = body.date or _today()
    try:
        parsed = date.fromisoformat(day)
    except ValueError:
        raise ApiError(400, 40001, "日期格式应为 YYYY-MM-DD") from None
    today = _today()
    if parsed.strftime("%Y-%m") != today[:7]:
        raise ApiError(400, 40001, "请假条只能请本月的假")
    with account_write(db, user.id):
        used = db.scalar(
            select(func.count())
            .select_from(LeavePass)
            .where(
                LeavePass.user_id == user.id,
                func.substr(LeavePass.date, 1, 7) == today[:7],
            )
        )
        if (used or 0) >= LEAVE_MONTH_LIMIT:
            raise ApiError(400, 40001, "本月请假条已用完（每月限 2 张）")
        dup = db.scalar(
            select(LeavePass.id).where(LeavePass.user_id == user.id, LeavePass.date == day)
        )
        if dup is not None:
            raise ApiError(409, 40902, "当天已使用请假条")
        row = LeavePass(user_id=user.id, date=day, reason=body.reason)
        db.add(row)
        db.commit()
        db.refresh(row)
        return ok(
            {
                "id": row.id,
                "date": row.date,
                "reason": row.reason,
                "created_at": iso(row.created_at),
            }
        )


@router.get("/leave-passes")
def list_leaves(user=Depends(get_current_user), db=Depends(get_db)):
    rows = db.scalars(
        select(LeavePass)
        .where(LeavePass.user_id == user.id)
        .order_by(LeavePass.date.desc())
        .limit(100)
    ).all()
    return ok(
        [
            {
                "id": r.id,
                "date": r.date,
                "reason": r.reason,
                "created_at": iso(r.created_at),
            }
            for r in rows
        ]
    )
