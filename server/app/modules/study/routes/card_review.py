"""CLZ-D01，本人卡片练习和正式到期复习。"""

from fastapi import APIRouter, Depends

from app.deps import get_current_user, get_db
from app.errors import ok
from app.infra.services.write_guard import account_write
from app.models.v3 import ClozeCard
from app.modules.study.routes.study_records import _owned
from app.modules.study.services import card_review

router = APIRouter(prefix="/cloze-cards/{card_id}/practice")


@router.get("")
def practice_state(card_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        return ok(card_review.state(db, _owned(db, ClozeCard, card_id, user.id)))


@router.post("/enroll")
def enroll_card(
    card_id: int, body: card_review.Enrollment, user=Depends(get_current_user), db=Depends(get_db)
):
    with account_write(db, user.id):
        result = card_review.enroll(db, _owned(db, ClozeCard, card_id, user.id), body)
        db.commit()
        return ok(result)


@router.post("/schedule")
def change_schedule(
    card_id: int,
    body: card_review.ScheduleChange,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    with account_write(db, user.id):
        result = card_review.reschedule(db, _owned(db, ClozeCard, card_id, user.id), body)
        db.commit()
        return ok(result)


@router.post("/aid")
def mark_aid(
    card_id: int, body: card_review.Aid, user=Depends(get_current_user), db=Depends(get_db)
):
    with account_write(db, user.id):
        result = card_review.record_aid(db, _owned(db, ClozeCard, card_id, user.id), body)
        db.commit()
        return ok(result)


@router.post("")
def submit_card(
    card_id: int, body: card_review.Submission, user=Depends(get_current_user), db=Depends(get_db)
):
    with account_write(db, user.id):
        result = card_review.submit(db, _owned(db, ClozeCard, card_id, user.id), body)
        db.commit()
        return ok(result)
