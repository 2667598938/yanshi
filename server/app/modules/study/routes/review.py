from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from app.deps import get_current_user, get_db
from app.errors import ApiError, ok
from app.infra.services.write_guard import account_write
from app.models.v3 import (
    ClozeCard,
    PaperScore,
)
from app.modules.study.routes.study_records import _owned
from app.serializers import iso
from app.time import utcnow

router = APIRouter()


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
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    year: int = Field(ge=1900, le=2100)
    subject: str = Field(min_length=1, max_length=100)
    score: float = Field(ge=0, le=1000, allow_inf_nan=False)
    attempt: int = Field(default=1, ge=1, le=2147483647)
    total_score: int | None = Field(default=None, ge=1, le=1000)
    elapsed_min: int | None = Field(default=None, ge=1, le=1440)
    weak_point: str | None = Field(default=None, min_length=1, max_length=100)
    error_reason: Literal["calc", "concept", "review", "method", "careless", "other"] | None = None

    @model_validator(mode="after")
    def check_scale(self):
        if self.total_score is not None and self.score > self.total_score:
            raise ValueError("得分不能超过试卷满分")
        return self


def _paper_payload(row):
    return {
        "id": row.id,
        "year": row.year,
        "subject": row.subject,
        "score": row.score,
        "total_score": row.total_score,
        "elapsed_min": row.elapsed_min,
        "weak_point": row.weak_point,
        "error_reason": row.error_reason,
        "attempt": row.attempt,
        "created_at": iso(row.created_at),
    }


@router.get("/paper-scores")
def list_papers(
    after_id: int | None = Query(None, ge=0, le=2147483647),
    limit: int = Query(500, ge=1, le=500),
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
    if after_id is not None:
        query = query.where(PaperScore.id > after_id).order_by(PaperScore.id)
    else:
        query = query.order_by(PaperScore.year, PaperScore.subject, PaperScore.attempt)
    rows = db.scalars(query.limit(limit)).all()
    return ok([_paper_payload(r) for r in rows])


@router.post("/paper-scores")
def create_paper(body: PaperInput, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        dup = db.scalar(
            select(PaperScore.id).where(
                PaperScore.user_id == user.id,
                PaperScore.year == body.year,
                PaperScore.subject == body.subject,
                PaperScore.attempt == body.attempt,
            )
        )
        if dup is not None:
            raise ApiError(409, 40902, "该年份该科目该刷次已有得分，请先删除再记")
        row = PaperScore(user_id=user.id, **body.model_dump())
        db.add(row)
        db.flush()
        db.commit()
        db.refresh(row)
        return ok({**_paper_payload(row), "stars_awarded": 0})


@router.delete("/paper-scores/{score_id}")
def delete_paper(score_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        db.delete(_owned(db, PaperScore, score_id, user.id))
        db.commit()
        return ok()
