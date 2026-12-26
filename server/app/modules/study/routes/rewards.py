from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.deps import get_current_user, get_db
from app.errors import ApiError, ok
from app.infra.services.write_guard import account_write
from app.models.v3 import (
    Redemption,
    Reward,
    StarEvent,
)
from app.modules.study.routes.study_records import _owned
from app.modules.study.services.stars import STAR_RULES, star_balance
from app.serializers import iso

router = APIRouter()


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
