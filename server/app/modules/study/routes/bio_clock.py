from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.deps import get_current_user, get_db
from app.errors import ApiError, ok
from app.infra.services.write_guard import account_write
from app.models.v3 import (
    BioClockCheck,
)
from app.modules.study.routes.study_records import _today

router = APIRouter()


# ---------------------------------------------------------------- 考场生物钟

BIO_CLOCK_ITEMS = [
    {"key": "wake", "period": "上午", "text": "7:00 起床洗漱"},
    {"key": "morning_memorize", "period": "上午", "text": "7:30–8:30 晨读与背诵"},
    {"key": "am_block", "period": "上午", "text": "8:30–11:30 第一学习块（数学 / 专业课）"},
    {"key": "lunch_rest", "period": "下午", "text": "12:00 午饭 + 午休 30 分钟"},
    {"key": "pm_block", "period": "下午", "text": "14:00–17:30 第二学习块（英语 / 专业课）"},
    {"key": "evening_block", "period": "晚间", "text": "19:00–21:30 第三学习块 + 错题复盘"},
    {"key": "plan_tomorrow", "period": "晚间", "text": "22:00 复盘今日 + 列明日任务"},
    {"key": "sleep", "period": "晚间", "text": "23:00 前入睡"},
]
BIO_CLOCK_KEYS = {item["key"] for item in BIO_CLOCK_ITEMS}


@router.get("/bio-clock")
def get_bio_clock(
    date_: str | None = None,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    day = date_ or _today()
    checked = {
        r[0]
        for r in db.execute(
            select(BioClockCheck.item_key).where(
                BioClockCheck.user_id == user.id, BioClockCheck.date == day
            )
        ).all()
    }
    return ok(
        {
            "date": day,
            "items": [{**item, "done": item["key"] in checked} for item in BIO_CLOCK_ITEMS],
        }
    )


class BioClockInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: str | None = Field(default=None, max_length=10)
    item_key: str = Field(min_length=1, max_length=40)
    done: bool


@router.post("/bio-clock")
def set_bio_clock(body: BioClockInput, user=Depends(get_current_user), db=Depends(get_db)):
    if body.item_key not in BIO_CLOCK_KEYS:
        raise ApiError(400, 40001, "未知的生物钟项目")
    day = body.date or _today()
    with account_write(db, user.id):
        row = db.get(BioClockCheck, (user.id, day, body.item_key))
        if body.done and row is None:
            db.add(BioClockCheck(user_id=user.id, date=day, item_key=body.item_key))
        elif not body.done and row is not None:
            db.delete(row)
        db.commit()
        return ok({"date": day, "item_key": body.item_key, "done": body.done})
