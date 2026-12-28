from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.deps import get_current_user, get_db
from app.errors import ApiError, ok
from app.infra.services.write_guard import account_write
from app.models.v3 import (
    Highlight,
)
from app.modules.study.routes.study_records import _owned, _today
from app.serializers import iso

router = APIRouter()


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
