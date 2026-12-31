"""Oldest-first review queues independent of recent administrative history."""

from sqlalchemy import func, select, tuple_

from ..errors import ApiError
from ..models import CommerceRefund
from ..time import utcnow
from . import commerce, marketing


def review_page(db, model, status, after, through, limit):
    refund = model is CommerceRefund
    if status != ("requested" if refund else "pending"):
        raise ApiError(400, 40001, "请选择待审核状态")
    if bool(after) != bool(through) or after > through:
        raise ApiError(400, 40001, "无效的审核分页参数")

    # Freeze the insertion boundary, not the status. Already reviewed rows should
    # disappear, and the previous cursor must remain usable after its review.
    filters = [model.status == status]
    if through:
        filters.append(model.id <= through)
    total, maximum = db.execute(select(func.count(), func.max(model.id)).where(*filters)).one()
    through = through or maximum or 0
    if after:
        cursor = db.get(model, after)
        if cursor is None:
            raise ApiError(400, 40001, "审核游标已失效，请刷新")
        filters.append(tuple_(model.created_at, model.id) > tuple_(cursor.created_at, cursor.id))
    stmt = commerce._refunds_with_credit() if refund else select(model)
    rows = db.execute(
        stmt.where(*filters, model.id <= through)
        .order_by(model.created_at, model.id)
        .limit(limit + 1)
    ).all()
    page = rows[:limit]
    if refund:
        now = utcnow()
        items = [
            commerce._refund_payload(row, order, commerce._credit_terms(bucket, now))
            for row, order, bucket in page
        ]
    else:
        items = marketing.claim_payloads(db, [row[0] for row in page], admin=True)
    return {
        "total": total,
        "through": through,
        "next_after": page[-1][0].id if len(rows) > limit else None,
        "items": items,
    }
