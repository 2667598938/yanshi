from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.deps import get_current_user, get_db
from app.errors import ApiError, ok
from app.infra.services.write_guard import account_write
from app.models import SessionFact
from app.models.v3 import (
    FocusReview,
)
from app.modules.study.services.stars import STAR_RULES, award_stars
from app.serializers import iso

router = APIRouter()


# ---------------------------------------------------------------- 专注复盘


class FocusReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str | None = Field(default=None, min_length=1, max_length=500)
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
    with account_write(db, user.id):
        fact = None
        if body.session_id:
            existing = db.scalar(
                select(FocusReview)
                .where(
                    FocusReview.user_id == user.id,
                    FocusReview.session_id == body.session_id,
                )
                .order_by(FocusReview.id)
                .limit(1)
            )
            if existing:
                if existing.rating != body.rating or existing.note != body.note:
                    raise ApiError(409, 40902, "该次专注已复盘，请查看已有记录")
                return ok({**_review_payload(existing), "stars_awarded": 0})
            fact = db.get(SessionFact, (user.id, body.session_id))
        row = FocusReview(
            user_id=user.id,
            session_id=body.session_id,
            rating=body.rating,
            note=body.note,
        )
        db.add(row)
        db.flush()
        # 离线记录可能晚于复盘上传，待本人会话校验通过后再发放奖励。
        paid = (
            fact
            and not fact.conflict
            and fact.actual_sec > 0
            and award_stars(db, user.id, "review", str(row.id))
        )
        db.commit()
        db.refresh(row)
        return ok({**_review_payload(row), "stars_awarded": STAR_RULES["review"] if paid else 0})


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
