"""本人错题和当前卡片版本按到期时间合读。分页不创建实例，也不代替结算。"""

import json
from base64 import b64decode, urlsafe_b64encode

from sqlalchemy import func, select

from app.errors import ApiError
from app.models.v3 import ClozeCard, ClozeCycle, ClozeVersion
from app.modules.study.services import repetition
from app.serializers import iso


def key(item):
    return item["due_at"], item["kind"], str(item["id"])


def cursor(value):
    try:
        data = json.loads(b64decode(value, altchars=b"-_", validate=True))
        if isinstance(data, list) and len(data) == 3:
            at, kind, rid = data
            if type(at) is int and kind in ("cloze", "mistake") and isinstance(rid, str):
                return at, kind, rid
    except (ValueError, RecursionError):
        pass
    raise ApiError(400, 40004, "复习列表位置无效，请重新加载")


def page(db, uid, now, mistakes, limit, after):
    start = cursor(after) if after is not None else None
    items = [dict(row, kind="mistake") for row in mistakes]
    current = (
        select(func.max(ClozeVersion.version))
        .where(ClozeVersion.card_id == ClozeCard.id)
        .correlate(ClozeCard)
        .scalar_subquery()
    )
    rows = db.execute(
        select(ClozeCard.id, ClozeCard.front, ClozeCard.created_at, ClozeCycle)
        .join(ClozeCycle, ClozeCycle.card_id == ClozeCard.id)
        .where(
            ClozeCard.user_id == uid,
            ClozeCycle.version == current,
            ClozeCycle.occurrence.is_not(None),
        )
    )
    for cid, front, created, cycle in rows:
        state = json.loads(cycle.state)
        due = repetition.due_ms(state)
        if due is not None and due <= now:
            items.append(
                dict(
                    kind="cloze",
                    id=cid,
                    question=front,
                    version=cycle.version,
                    created_at=iso(created),
                    due_at=due,
                    stage=repetition.stage_of(state),
                    occurrence=cycle.occurrence,
                )
            )
    eligible = [row for row in items if start is None or key(row) > start]
    eligible.sort(key=key)
    token = None
    if len(eligible) > limit:
        value = json.dumps(key(eligible[limit - 1]), ensure_ascii=False).encode()
        token = urlsafe_b64encode(value).decode()
    return {"server_time": now, "total": len(items), "items": eligible[:limit], "next": token}
