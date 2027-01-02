import json
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import select

from ..deps import get_current_user, get_db
from ..errors import ok
from ..models import LearningChange, LearningRecord, TimeNode
from ..services.write_guard import account_write

router = APIRouter(prefix="/api/v1/time-nodes", tags=["time-nodes"])


def _init_nodes(db, user):
    try:
        exam_day = date.fromisoformat(user.exam_date)
    except (ValueError, TypeError):
        # Leave initialization pending until the account has its own date.
        return
    if exam_day.isoformat() != user.exam_date:
        return
    score_day = date(min(exam_day.year + 1, 9999), 2, 20)
    for key, name, day in [
        ("exam", "考研初试", exam_day.isoformat()),
        ("score", "初试出分", score_day.isoformat()),
    ]:
        record_id = f"time-node-{key}"
        if db.get(LearningRecord, (user.id, record_id)):
            continue
        value = dict(node_name=name, target_date=day, show_on_home=True, custom_msg="")
        db.add(TimeNode(user_id=user.id, id=record_id, **value))
        db.add(
            LearningRecord(
                user_id=user.id,
                id=record_id,
                body=json.dumps(
                    {"id": record_id, "type": "timeNode", "value": value},
                    ensure_ascii=False,
                ),
                revision=1,
                deleted=0,
            )
        )
        db.add(LearningChange(user_id=user.id, record_id=record_id, revision=1))
    user.time_nodes_initialized = True


@router.get("")
def nodes(user=Depends(get_current_user), db=Depends(get_db)):
    if user.exam_date and not user.time_nodes_initialized:
        # 首次初始化写库：BEGIN IMMEDIATE/行锁 + 双检，避免多进程重复插入。
        with account_write(db, user.id):
            db.refresh(user, with_for_update=True)
            if not user.time_nodes_initialized:
                _init_nodes(db, user)
            db.commit()
    records = db.execute(
        select(LearningRecord.id, LearningRecord.revision, LearningRecord.body).where(
            LearningRecord.user_id == user.id,
            LearningRecord.deleted == 0,
            LearningRecord.kind_expression(db) == "timeNode",
        )
    )
    return ok([{"id": r.id, "_rev": r.revision, **json.loads(r.body)["value"]} for r in records])
