from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.deps import get_current_user, get_db
from app.errors import ok
from app.infra.services.write_guard import account_write
from app.models.v3 import (
    FocusReview,
)
from app.modules.study.services.stars import STAR_RULES, award_stars
from app.serializers import iso

router = APIRouter()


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
    with account_write(db, user.id):
        row = FocusReview(
            user_id=user.id,
            session_id=body.session_id,
            rating=body.rating,
            note=body.note,
        )
        db.add(row)
        db.flush()
        award_stars(db, user.id, "review", str(row.id))
        db.commit()
        db.refresh(row)
        return ok({**_review_payload(row), "stars_awarded": STAR_RULES["review"]})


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
