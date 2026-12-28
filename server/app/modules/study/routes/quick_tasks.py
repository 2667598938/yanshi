import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.deps import get_current_user, get_db
from app.errors import ok
from app.infra.services.write_guard import account_write
from app.models.v3 import (
    QuickTaskSlot,
)
from app.modules.study.routes.study_records import _create_task_record, _owned, _today
from app.serializers import iso

router = APIRouter()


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
