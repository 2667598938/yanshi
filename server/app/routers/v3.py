"""原型 v3 新增接口（W1：后端基础）。

前缀 /api/v1/v3。全部为当前登录用户本人数据：每条查询都按
user_id 过滤，访问他人数据按不存在处理（404）。

日期口径：与专注会话 SessionFact.study_date 一致，取北京时间
（UTC+8）的 YYYY-MM-DD；库内时间戳仍用项目统一的 naive UTC。

任务说明：任务没有独立表，存在 LearningRecord 的 JSON 里
（type='task'，字段见 app/schemas/task.py：title / subjectId /
dueDate / estimatedMin / acceptCriteria / done），结转与快捷槽
直接读写该 JSON。
"""

import json
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from ..deps import get_current_user, get_db
from ..errors import ApiError, ok
from ..models import LearningChange, LearningRecord, SessionFact, TimeNode
from ..models.v3 import (
    AdmissionChoice,
    AdmissionProfile,
    BioClockCheck,
    Checkin,
    ClozeCard,
    FocusReview,
    Highlight,
    LeavePass,
    PaperScore,
    QuickTaskSlot,
    Redemption,
    Reward,
    StarEvent,
)
from ..serializers import iso
from ..services.stars import STAR_RULES, award_stars, star_balance
from ..services.write_guard import account_write
from ..time import utcnow
from .public import config_get

router = APIRouter(prefix="/api/v1/v3", tags=["v3"])

# 北京时间（与 SessionFact.study_date 的口径一致，见 schemas/session.py）。
CN = timedelta(hours=8)

LEAVE_MONTH_LIMIT = 2


def _today() -> str:
    return (utcnow() + CN).date().isoformat()


def _tomorrow(today: str) -> str:
    return (date.fromisoformat(today) + timedelta(days=1)).isoformat()


def _owned(db, model, row_id, user_id):
    row = db.get(model, row_id)
    if row is None or getattr(row, "user_id", None) != user_id:
        raise ApiError(404, 40401, "资源不存在")
    return row


def _exam_date(db, user) -> date:
    try:
        return date.fromisoformat(user.exam_date or config_get(db, "exam_date", "2027-12-25"))
    except (ValueError, TypeError):
        return date(2027, 12, 25)


def _task_records(db, user_id):
    """全部未删除的任务记录 [(LearningRecord, body-dict)]。"""
    rows = db.scalars(
        select(LearningRecord).where(
            LearningRecord.user_id == user_id,
            LearningRecord.deleted == 0,
            func.json_extract(LearningRecord.body, "$.type") == "task",
        )
    ).all()
    return [(r, json.loads(r.body)) for r in rows]


def _create_task_record(db, user_id, record_id, title, subject, due, minutes):
    body = {
        "id": record_id,
        "type": "task",
        "title": title,
        "subjectId": subject or "other",
        "dueDate": due,
        "estimatedMin": minutes,
        "acceptCriteria": "",
        "done": 0,
    }
    db.add(
        LearningRecord(
            user_id=user_id,
            id=record_id,
            body=json.dumps(body, ensure_ascii=False),
            revision=1,
            deleted=0,
        )
    )
    db.add(LearningChange(user_id=user_id, record_id=record_id, revision=1))
    return body


def _create_time_node(db, user_id, record_id, name, target_day):
    """建一个真实时间节点（与 time_nodes._init_nodes 同构）；已存在则跳过。"""
    if db.get(LearningRecord, (user_id, record_id)):
        return False
    value = dict(node_name=name, target_date=target_day, show_on_home=True, custom_msg="")
    db.add(TimeNode(user_id=user_id, id=record_id, **value))
    db.add(
        LearningRecord(
            user_id=user_id,
            id=record_id,
            body=json.dumps(
                {"id": record_id, "type": "timeNode", "value": value},
                ensure_ascii=False,
            ),
            revision=1,
            deleted=0,
        )
    )
    db.add(LearningChange(user_id=user_id, record_id=record_id, revision=1))
    return True


# ---------------------------------------------------------------- 挖空背诵


class ClozeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    front: str = Field(min_length=1, max_length=5000)
    answer: str = Field(min_length=1, max_length=500)
    subject: str | None = Field(default=None, max_length=100)


def _cloze_payload(row):
    return {
        "id": row.id,
        "front": row.front,
        "answer": row.answer,
        "subject": row.subject,
        "created_at": iso(row.created_at),
        "updated_at": iso(row.updated_at),
    }


@router.get("/cloze-cards")
def list_cloze(subject: str | None = None, user=Depends(get_current_user), db=Depends(get_db)):
    query = select(ClozeCard).where(ClozeCard.user_id == user.id)
    if subject:
        query = query.where(ClozeCard.subject == subject)
    rows = db.scalars(query.order_by(ClozeCard.id.desc()).limit(200)).all()
    return ok([_cloze_payload(r) for r in rows])


@router.post("/cloze-cards")
def create_cloze(body: ClozeInput, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        row = ClozeCard(user_id=user.id, front=body.front, answer=body.answer, subject=body.subject)
        db.add(row)
        db.commit()
        db.refresh(row)
        return ok(_cloze_payload(row))


@router.get("/cloze-cards/{card_id}")
def get_cloze(card_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    return ok(_cloze_payload(_owned(db, ClozeCard, card_id, user.id)))


@router.put("/cloze-cards/{card_id}")
def update_cloze(
    card_id: int, body: ClozeInput, user=Depends(get_current_user), db=Depends(get_db)
):
    with account_write(db, user.id):
        row = _owned(db, ClozeCard, card_id, user.id)
        row.front, row.answer, row.subject = body.front, body.answer, body.subject
        row.updated_at = utcnow()
        db.commit()
        return ok(_cloze_payload(row))


@router.delete("/cloze-cards/{card_id}")
def delete_cloze(card_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        db.delete(_owned(db, ClozeCard, card_id, user.id))
        db.commit()
        return ok()


# ---------------------------------------------------------------- 真题套卷


class PaperInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    year: int = Field(ge=1900, le=2100)
    subject: str = Field(min_length=1, max_length=100)
    score: float = Field(ge=0, le=1000)
    attempt: int = Field(default=1, ge=1, le=2)


def _paper_payload(row):
    return {
        "id": row.id,
        "year": row.year,
        "subject": row.subject,
        "score": row.score,
        "attempt": row.attempt,
        "created_at": iso(row.created_at),
    }


@router.get("/paper-scores")
def list_papers(
    year: int | None = None,
    subject: str | None = None,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    query = select(PaperScore).where(PaperScore.user_id == user.id)
    if year is not None:
        query = query.where(PaperScore.year == year)
    if subject:
        query = query.where(PaperScore.subject == subject)
    rows = db.scalars(
        query.order_by(PaperScore.year, PaperScore.subject, PaperScore.attempt).limit(500)
    ).all()
    return ok([_paper_payload(r) for r in rows])


@router.post("/paper-scores")
def create_paper(body: PaperInput, user=Depends(get_current_user), db=Depends(get_db)):
    subject = body.subject.strip()
    with account_write(db, user.id):
        dup = db.scalar(
            select(PaperScore.id).where(
                PaperScore.user_id == user.id,
                PaperScore.year == body.year,
                PaperScore.subject == subject,
                PaperScore.attempt == body.attempt,
            )
        )
        if dup is not None:
            raise ApiError(409, 40902, "该年份该科目该刷次已有得分，请先删除再记")
        row = PaperScore(
            user_id=user.id,
            year=body.year,
            subject=subject,
            score=body.score,
            attempt=body.attempt,
        )
        db.add(row)
        db.flush()
        # 星光 ref 用自然键而非 row.id：删除后重建同一套卷不重复发。
        awarded = award_stars(
            db, user.id, "paper", f"{body.year}:{subject}:{body.attempt}"
        )
        db.commit()
        db.refresh(row)
        return ok(
            {**_paper_payload(row), "stars_awarded": STAR_RULES["paper"] if awarded else 0}
        )


@router.delete("/paper-scores/{score_id}")
def delete_paper(score_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        db.delete(_owned(db, PaperScore, score_id, user.id))
        db.commit()
        return ok()


# ---------------------------------------------------------------- 星光与奖励商店

DEFAULT_REWARDS = [
    ("看一集喜欢的剧", 50),
    ("喝一杯奶茶", 80),
    ("休息半天不学习", 150),
    ("买一本想要的书", 200),
    ("吃一顿大餐", 300),
]


def _ensure_default_rewards(db):
    if db.scalar(select(Reward.id).where(Reward.user_id.is_(None)).limit(1)) is None:
        for title, cost in DEFAULT_REWARDS:
            db.add(Reward(user_id=None, title=title, cost=cost))
        db.flush()


def _reward_payload(row):
    return {
        "id": row.id,
        "user_id": row.user_id,
        "official": row.user_id is None,
        "title": row.title,
        "cost": row.cost,
        "created_at": iso(row.created_at),
    }


@router.get("/stars")
def get_stars(user=Depends(get_current_user), db=Depends(get_db)):
    events = db.scalars(
        select(StarEvent)
        .where(StarEvent.user_id == user.id)
        .order_by(StarEvent.id.desc())
        .limit(20)
    ).all()
    return ok(
        {
            "balance": star_balance(db, user.id),
            "rules": STAR_RULES,
            "events": [
                {
                    "id": e.id,
                    "source": e.source,
                    "amount": e.amount,
                    "ref": e.ref,
                    "created_at": iso(e.created_at),
                }
                for e in events
            ],
        }
    )


@router.get("/rewards")
def list_rewards(user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        _ensure_default_rewards(db)
        db.commit()
    rows = db.scalars(
        select(Reward)
        .where((Reward.user_id.is_(None)) | (Reward.user_id == user.id))
        .order_by(Reward.user_id.is_not(None), Reward.id)
        .limit(200)
    ).all()
    return ok([_reward_payload(r) for r in rows])


class RewardInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    cost: int = Field(ge=1, le=100000)


@router.post("/rewards")
def create_reward(body: RewardInput, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        row = Reward(user_id=user.id, title=body.title, cost=body.cost)
        db.add(row)
        db.commit()
        db.refresh(row)
        return ok(_reward_payload(row))


@router.put("/rewards/{reward_id}")
def update_reward(
    reward_id: int, body: RewardInput, user=Depends(get_current_user), db=Depends(get_db)
):
    with account_write(db, user.id):
        row = _owned(db, Reward, reward_id, user.id)
        if row.user_id is None:
            raise ApiError(404, 40401, "资源不存在")
        row.title, row.cost = body.title, body.cost
        db.commit()
        return ok(_reward_payload(row))


@router.delete("/rewards/{reward_id}")
def delete_reward(reward_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        row = _owned(db, Reward, reward_id, user.id)
        if row.user_id is None:
            raise ApiError(404, 40401, "资源不存在")
        db.delete(row)
        db.commit()
        return ok()


@router.post("/rewards/{reward_id}/redeem")
def redeem_reward(reward_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        row = db.get(Reward, reward_id)
        if row is None or (row.user_id is not None and row.user_id != user.id):
            raise ApiError(404, 40401, "资源不存在")
        balance = star_balance(db, user.id)
        if balance < row.cost:
            raise ApiError(
                400,
                40001,
                "星光不足",
                data={"balance": balance, "cost": row.cost},
            )
        rec = Redemption(
            user_id=user.id,
            reward_id=row.id,
            reward_title=row.title,
            cost=row.cost,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return ok(
            {
                "id": rec.id,
                "reward_id": rec.reward_id,
                "reward_title": rec.reward_title,
                "cost": rec.cost,
                "balance": star_balance(db, user.id),
                "created_at": iso(rec.created_at),
            }
        )


@router.get("/redemptions")
def list_redemptions(user=Depends(get_current_user), db=Depends(get_db)):
    rows = db.scalars(
        select(Redemption)
        .where(Redemption.user_id == user.id)
        .order_by(Redemption.id.desc())
        .limit(100)
    ).all()
    return ok(
        [
            {
                "id": r.id,
                "reward_id": r.reward_id,
                "reward_title": r.reward_title,
                "cost": r.cost,
                "created_at": iso(r.created_at),
            }
            for r in rows
        ]
    )


# ---------------------------------------------------------------- 专注复盘


class FocusReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str | None = Field(default=None, max_length=500)
    rating: int = Field(ge=1, le=5)
    note: str = Field(default="", max_length=500)


def _review_payload(row):
    return {
        "id": row.id,
        "session_id": row.session_id,
        "rating": row.rating,
        "note": row.note,
        "created_at": iso(row.created_at),
    }


@router.post("/focus-reviews")
def create_review(body: FocusReviewInput, user=Depends(get_current_user), db=Depends(get_db)):
    session_id = (body.session_id or "").strip()
    if not session_id:
        raise ApiError(400, 40001, "复盘须关联一次专注会话")
    with account_write(db, user.id):
        existing = db.scalar(
            select(FocusReview).where(
                FocusReview.user_id == user.id, FocusReview.session_id == session_id
            )
        )
        if existing is not None:
            # 同一会话只复盘一次：重复提交幂等返回首次记录，不重复发星光。
            payload = {**_review_payload(existing), "stars_awarded": 0}
            db.rollback()  # 关闭 account_write 的写事务，不留锁
            return ok(payload)
        row = FocusReview(
            user_id=user.id,
            session_id=session_id,
            rating=body.rating,
            note=body.note,
        )
        db.add(row)
        db.flush()
        # 星光只发给真实存在的专注会话（ref=会话 id，同一会话只发一次）；
        # 会话尚在同步队列时先记复盘，会话落库后由 refresh_facts 补发。
        fact = db.get(SessionFact, (user.id, session_id))
        awarded = bool(
            fact
            and not fact.conflict
            and fact.actual_sec > 0
            and award_stars(db, user.id, "review", session_id)
        )
        db.commit()
        db.refresh(row)
        return ok(
            {**_review_payload(row), "stars_awarded": STAR_RULES["review"] if awarded else 0}
        )


@router.get("/focus-reviews")
def list_reviews(
    session_id: str | None = None,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    query = select(FocusReview).where(FocusReview.user_id == user.id)
    if session_id:
        query = query.where(FocusReview.session_id == session_id)
    rows = db.scalars(query.order_by(FocusReview.id.desc()).limit(100)).all()
    return ok([_review_payload(r) for r in rows])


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


# ---------------------------------------------------------------- 今日高光


class HighlightInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: str | None = Field(default=None, max_length=10)
    text: str = Field(min_length=1, max_length=500)


@router.get("/highlights")
def list_highlights(
    date_: str | None = None,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    day = date_ or _today()
    rows = db.scalars(
        select(Highlight)
        .where(Highlight.user_id == user.id, Highlight.date == day)
        .order_by(Highlight.id.desc())
        .limit(100)
    ).all()
    return ok(
        [
            {
                "id": r.id,
                "date": r.date,
                "text": r.text,
                "created_at": iso(r.created_at),
            }
            for r in rows
        ]
    )


@router.post("/highlights")
def create_highlight(body: HighlightInput, user=Depends(get_current_user), db=Depends(get_db)):
    day = body.date or _today()
    try:
        date.fromisoformat(day)
    except ValueError:
        raise ApiError(400, 40001, "日期格式应为 YYYY-MM-DD") from None
    with account_write(db, user.id):
        row = Highlight(user_id=user.id, date=day, text=body.text)
        db.add(row)
        db.commit()
        db.refresh(row)
        return ok(
            {
                "id": row.id,
                "date": row.date,
                "text": row.text,
                "created_at": iso(row.created_at),
            }
        )


@router.delete("/highlights/{hl_id}")
def delete_highlight(hl_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        db.delete(_owned(db, Highlight, hl_id, user.id))
        db.commit()
        return ok()


# ---------------------------------------------------------------- 快捷任务槽


class QuickSlotInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    subject: str | None = Field(default=None, max_length=100)
    minutes: int = Field(default=0, ge=0, le=1440)
    sort: int = Field(default=0, ge=0, le=10000)


def _slot_payload(row):
    return {
        "id": row.id,
        "title": row.title,
        "subject": row.subject,
        "minutes": row.minutes,
        "sort": row.sort,
        "created_at": iso(row.created_at),
    }


@router.get("/quick-task-slots")
def list_slots(user=Depends(get_current_user), db=Depends(get_db)):
    rows = db.scalars(
        select(QuickTaskSlot)
        .where(QuickTaskSlot.user_id == user.id)
        .order_by(QuickTaskSlot.sort, QuickTaskSlot.id)
        .limit(100)
    ).all()
    return ok([_slot_payload(r) for r in rows])


@router.post("/quick-task-slots")
def create_slot(body: QuickSlotInput, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        row = QuickTaskSlot(
            user_id=user.id,
            title=body.title,
            subject=body.subject,
            minutes=body.minutes,
            sort=body.sort,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return ok(_slot_payload(row))


@router.put("/quick-task-slots/{slot_id}")
def update_slot(
    slot_id: int, body: QuickSlotInput, user=Depends(get_current_user), db=Depends(get_db)
):
    with account_write(db, user.id):
        row = _owned(db, QuickTaskSlot, slot_id, user.id)
        row.title, row.subject, row.minutes, row.sort = (
            body.title,
            body.subject,
            body.minutes,
            body.sort,
        )
        db.commit()
        return ok(_slot_payload(row))


@router.delete("/quick-task-slots/{slot_id}")
def delete_slot(slot_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        db.delete(_owned(db, QuickTaskSlot, slot_id, user.id))
        db.commit()
        return ok()


@router.post("/quick-task-slots/{slot_id}/start")
def start_slot(slot_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    """按槽创建一个真实任务（LearningRecord type=task，dueDate=今天）。"""
    with account_write(db, user.id):
        slot = _owned(db, QuickTaskSlot, slot_id, user.id)
        record_id = "task-" + uuid.uuid4().hex[:16]
        body = _create_task_record(
            db,
            user.id,
            record_id,
            slot.title,
            slot.subject,
            _today(),
            slot.minutes,
        )
        db.commit()
        return ok({**body, "record_id": record_id, "revision": 1})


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


# ---------------------------------------------------------------- 复试调剂


class AdmissionProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    initial_total: int | None = Field(default=None, ge=0, le=1000)
    initial_full: int = Field(default=500, ge=1, le=1000)
    retest_total: int | None = Field(default=None, ge=0, le=1000)
    retest_full: int = Field(default=100, ge=1, le=1000)
    initial_weight: float = Field(default=0.6, ge=0, le=1)
    target_total: int | None = Field(default=None, ge=0, le=1000)


def _profile_payload(row):
    if row is None:
        return {
            "initial_total": None,
            "initial_full": 500,
            "retest_total": None,
            "retest_full": 100,
            "initial_weight": 0.6,
            "target_total": None,
        }
    return {
        "initial_total": row.initial_total,
        "initial_full": row.initial_full,
        "retest_total": row.retest_total,
        "retest_full": row.retest_full,
        "initial_weight": row.initial_weight,
        "target_total": row.target_total,
        "updated_at": iso(row.updated_at),
    }


@router.get("/admission/profile")
def get_admission_profile(user=Depends(get_current_user), db=Depends(get_db)):
    return ok(_profile_payload(db.get(AdmissionProfile, user.id)))


@router.put("/admission/profile")
def put_admission_profile(
    body: AdmissionProfileInput, user=Depends(get_current_user), db=Depends(get_db)
):
    with account_write(db, user.id):
        row = db.get(AdmissionProfile, user.id)
        if row is None:
            row = AdmissionProfile(user_id=user.id)
            db.add(row)
        row.initial_total = body.initial_total
        row.initial_full = body.initial_full
        row.retest_total = body.retest_total
        row.retest_full = body.retest_full
        row.initial_weight = body.initial_weight
        row.target_total = body.target_total
        row.updated_at = utcnow()
        db.commit()
        return ok(_profile_payload(row))


class AdmissionCalcInput(BaseModel):
    """纯计算，不写库：缺省的满分与权重取本人档案里的值，再取默认值。"""

    model_config = ConfigDict(extra="forbid")
    initial_score: float = Field(ge=0, le=1000)
    retest_score: float = Field(ge=0, le=1000)
    initial_full: int | None = Field(default=None, ge=1, le=1000)
    retest_full: int | None = Field(default=None, ge=1, le=1000)
    initial_weight: float | None = Field(default=None, ge=0, le=1)


@router.post("/admission/calc")
def calc_admission(body: AdmissionCalcInput, user=Depends(get_current_user), db=Depends(get_db)):
    profile = db.get(AdmissionProfile, user.id)
    initial_full = body.initial_full or (profile.initial_full if profile else 500)
    retest_full = body.retest_full or (profile.retest_full if profile else 100)
    weight = (
        body.initial_weight
        if body.initial_weight is not None
        else (profile.initial_weight if profile else 0.6)
    )
    if body.initial_score > initial_full or body.retest_score > retest_full:
        raise ApiError(400, 40001, "分数不能超过满分")
    # 各科先折算成百分制再加权；综合总分再按初试满分折回，便于与目标总分比较。
    weighted_percent = (
        body.initial_score / initial_full * 100 * weight
        + body.retest_score / retest_full * 100 * (1 - weight)
    )
    return ok(
        {
            "initial_score": body.initial_score,
            "retest_score": body.retest_score,
            "initial_full": initial_full,
            "retest_full": retest_full,
            "initial_weight": weight,
            "weighted_percent": round(weighted_percent, 2),
            "total": round(weighted_percent / 100 * initial_full, 2),
        }
    )


class AdmissionChoiceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    school: str = Field(min_length=1, max_length=100)
    major: str = Field(min_length=1, max_length=200)


def _choice_payload(row):
    return {
        "id": row.id,
        "school": row.school,
        "major": row.major,
        "locked": row.locked_at is not None,
        "locked_at": iso(row.locked_at),
        "created_at": iso(row.created_at),
    }


@router.get("/admission/choices")
def list_choices(user=Depends(get_current_user), db=Depends(get_db)):
    rows = db.scalars(
        select(AdmissionChoice)
        .where(AdmissionChoice.user_id == user.id)
        .order_by(AdmissionChoice.id)
        .limit(100)
    ).all()
    return ok([_choice_payload(r) for r in rows])


@router.post("/admission/choices")
def create_choice(body: AdmissionChoiceInput, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        dup = db.scalar(
            select(AdmissionChoice.id).where(
                AdmissionChoice.user_id == user.id,
                AdmissionChoice.school == body.school,
                AdmissionChoice.major == body.major,
            )
        )
        if dup is not None:
            raise ApiError(409, 40902, "该志愿已存在")
        row = AdmissionChoice(user_id=user.id, school=body.school, major=body.major)
        db.add(row)
        db.commit()
        db.refresh(row)
        return ok(_choice_payload(row))


@router.post("/admission/choices/{choice_id}/lock")
def lock_choice(choice_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        row = _owned(db, AdmissionChoice, choice_id, user.id)
        if row.locked_at is None:
            row.locked_at = utcnow()
            db.commit()
        return ok(_choice_payload(row))


@router.post("/admission/choices/{choice_id}/unlock")
def unlock_choice(choice_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        row = _owned(db, AdmissionChoice, choice_id, user.id)
        if row.locked_at is not None:
            row.locked_at = None
            db.commit()
        return ok(_choice_payload(row))


@router.delete("/admission/choices/{choice_id}")
def delete_choice(choice_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        db.delete(_owned(db, AdmissionChoice, choice_id, user.id))
        db.commit()
        return ok()


# ---------------------------------------------------------------- 排程模板

SCHEDULE_TEMPLATES = [
    {
        "key": "foundation",
        "name": "基础版",
        "description": "打地基：过大纲、过基础课、过第一轮专业课",
        "items": [
            {
                "title": "基础阶段启动：通读全部考试大纲，定科目与资料",
                "offset_days_before_exam": 365,
                "note": "先定方向再动手",
            },
            {
                "title": "数学基础课 + 核心公式过一遍",
                "offset_days_before_exam": 300,
                "note": "公式要能默写",
            },
            {
                "title": "英语核心词过半，长难句每天 10 句",
                "offset_days_before_exam": 270,
                "note": "单词不断档",
            },
            {
                "title": "专业课第一轮通读，画知识框架",
                "offset_days_before_exam": 240,
                "note": "先搭框架再填细节",
            },
            {
                "title": "基础阶段复盘：查漏补缺，调下一阶段计划",
                "offset_days_before_exam": 180,
                "note": "复盘后再进强化",
            },
        ],
    },
    {
        "key": "intensive",
        "name": "强化版",
        "description": "提能力：真题分类刷、错题归档、专业课二轮",
        "items": [
            {
                "title": "强化阶段启动：真题分类刷题",
                "offset_days_before_exam": 180,
                "note": "按题型刷，不按年份刷",
            },
            {
                "title": "数学强化题册过半，错题开始归档",
                "offset_days_before_exam": 150,
                "note": "错题本从这里开始",
            },
            {
                "title": "英语真题一刷完成，阅读方法定型",
                "offset_days_before_exam": 120,
                "note": "方法定型比题量重要",
            },
            {
                "title": "专业课第二轮：背诵 + 框架默写",
                "offset_days_before_exam": 90,
                "note": "能默写才算会",
            },
            {
                "title": "强化复盘：模考一次，定冲刺重点",
                "offset_days_before_exam": 60,
                "note": "用模考找短板",
            },
        ],
    },
    {
        "key": "sprint",
        "name": "冲刺版",
        "description": "收口：全真模考、二刷错题、调作息",
        "items": [
            {
                "title": "冲刺阶段启动：全真模考每周 1 套",
                "offset_days_before_exam": 60,
                "note": "按考场时间做",
            },
            {
                "title": "真题二刷：只刷错题与高频题型",
                "offset_days_before_exam": 45,
                "note": "不再开新题",
            },
            {
                "title": "专业课背诵收口，押题范围确认",
                "offset_days_before_exam": 30,
                "note": "收口不贪多",
            },
            {
                "title": "作息调到考场生物钟",
                "offset_days_before_exam": 14,
                "note": "按生物钟清单执行",
            },
            {
                "title": "最后模考 + 证件 / 文具 / 路线确认",
                "offset_days_before_exam": 7,
                "note": "提前踩点",
            },
            {
                "title": "只看错题本与框架，不开新题",
                "offset_days_before_exam": 3,
                "note": "稳住心态",
            },
            {
                "title": "考前一天：早睡，检查考试用品",
                "offset_days_before_exam": 1,
                "note": "早睡比多看一页重要",
            },
        ],
    },
]


@router.get("/schedule-templates")
def list_templates(user=Depends(get_current_user), db=Depends(get_db)):
    return ok(SCHEDULE_TEMPLATES)


@router.post("/schedule-templates/{key}/apply")
def apply_template(key: str, user=Depends(get_current_user), db=Depends(get_db)):
    template = next((t for t in SCHEDULE_TEMPLATES if t["key"] == key), None)
    if template is None:
        raise ApiError(404, 40401, "模板不存在")
    exam = _exam_date(db, user)
    created, skipped = [], 0
    with account_write(db, user.id):
        for idx, item in enumerate(template["items"]):
            target = (exam - timedelta(days=item["offset_days_before_exam"])).isoformat()
            record_id = f"tpl-{key}-{idx}"
            if _create_time_node(db, user.id, record_id, item["title"], target):
                created.append({"id": record_id, "title": item["title"], "target_date": target})
            else:
                skipped += 1
        db.commit()
        return ok(
            {
                "template": key,
                "exam_date": exam.isoformat(),
                "created": len(created),
                "skipped": skipped,
                "nodes": created,
            }
        )


# ---------------------------------------------------------------- 任务结转 / 总览板


@router.post("/tasks/rollover")
def rollover_tasks(user=Depends(get_current_user), db=Depends(get_db)):
    """把未完成的今日任务结转到明日。

    任务存在 LearningRecord JSON 里（无独立 tasks 表、无日期列），
    结转即改 body.dueDate 并 +1 revision、记一条 LearningChange。
    """
    today = _today()
    tomorrow = _tomorrow(today)
    moved = []
    with account_write(db, user.id):
        for record, body in _task_records(db, user.id):
            if body.get("dueDate") == today and not body.get("done"):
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
    tasks = [b for _, b in _task_records(db, user.id) if b.get("dueDate") == today]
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
