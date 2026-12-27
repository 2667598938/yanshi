"""本人错题和当前卡片版本按到期时间合读。分页不创建实例，也不代替结算。"""

import json
from base64 import b64decode, urlsafe_b64encode
from heapq import nsmallest
from itertools import chain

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


def _cards(db, uid, now):
    current = (
        select(func.max(ClozeVersion.version))
        .where(ClozeVersion.card_id == ClozeCard.id)
        .correlate(ClozeCard)
        .scalar_subquery()
    )
    rows = db.execute(
        select(
            ClozeCard.id,
            ClozeCard.front,
            ClozeCard.created_at,
            ClozeCycle.version,
            ClozeCycle.state,
            ClozeCycle.occurrence,
        )
        .join(ClozeCycle, ClozeCycle.card_id == ClozeCard.id)
        .where(
            ClozeCard.user_id == uid,
            ClozeCycle.version == current,
            ClozeCycle.occurrence.is_not(None),
        )
        .execution_options(yield_per=256)
    )
    for cid, front, created, version, payload, occurrence in rows:
        state = json.loads(payload)
        due = repetition.due_ms(state)
        if due is not None and due <= now:
            yield dict(
                kind="cloze",
                id=cid,
                question=front,
                version=version,
                created_at=iso(created),
                due_at=due,
                stage=repetition.stage_of(state),
                occurrence=occurrence,
            )


def page(db, uid, now, mistakes, limit, after):
    start = cursor(after) if after is not None else None
    total = 0

    def eligible():
        nonlocal total
        questions = (dict(row, kind="mistake") for row in mistakes)
        for item in chain(questions, _cards(db, uid, now)):
            total += 1
            if start is None or key(item) > start:
                yield item

    # 仍返回本人全部到期数，只在内存保留本页和用来判断下一页的一项。
    rows = nsmallest(limit + 1, eligible(), key=key)
    token = None
    if len(rows) > limit:
        rows.pop()
        value = json.dumps(key(rows[-1]), ensure_ascii=False).encode()
        token = urlsafe_b64encode(value).decode()
    return {"server_time": now, "total": total, "items": rows, "next": token}
