import json
from datetime import date, timedelta

from sqlalchemy import select

from app.errors import ApiError
from app.models import LearningChange, LearningRecord, TimeNode
from app.modules.study.services.records import record_type
from app.time import utcnow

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
        return date.fromisoformat(user.exam_date)
    except (ValueError, TypeError):
        raise ApiError(422, 42201, "请先设置考试日期，再应用计划模板") from None


def _task_records(db, user_id):
    """全部未删除的任务记录 [(LearningRecord, body-dict)]。"""
    rows = db.scalars(
        select(LearningRecord).where(
            LearningRecord.user_id == user_id,
            LearningRecord.deleted == 0,
            record_type(db) == "task",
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
    db.add(LearningChange(user_id=user_id, record_id=record_id, record_type="task", revision=1))
    return body


def _create_time_node(db, user_id, record_id, name, target_day, *, source=None):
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
                {
                    "id": record_id,
                    "type": "timeNode",
                    "value": value,
                    **({"templateSource": source} if source else {}),
                },
                ensure_ascii=False,
            ),
            revision=1,
            deleted=0,
        )
    )
    db.add(LearningChange(user_id=user_id, record_id=record_id, revision=1))
    return True
