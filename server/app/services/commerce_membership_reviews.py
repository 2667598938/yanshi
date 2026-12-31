"""Cash is already final. Resolving a case never changes money or membership."""

import json

from sqlalchemy import func, select

from ..errors import ApiError
from ..models import Audit, CommerceLedger, CommerceOrder, CommerceRefund
from ..serializers import iso
from . import commerce


def pending(db, order_no, refund_no, after, through, limit):
    if bool(after) != bool(through) or after > through:
        raise ApiError(400, 40001, "无效的待核分页参数")
    query = (
        select(CommerceRefund, CommerceOrder.order_no)
        .join(CommerceOrder, CommerceOrder.id == CommerceRefund.order_id)
        .where(
            CommerceRefund.status == "success", CommerceRefund.membership_review_required.is_(True)
        )
    )
    if order_no:
        query = query.where(CommerceOrder.order_no == order_no)
    if refund_no:
        query = query.where(CommerceRefund.refund_no == refund_no)
    if through:
        query = query.where(CommerceRefund.id <= through)
    total, maximum = db.execute(
        query.with_only_columns(func.count(), func.max(CommerceRefund.id))
    ).one()
    through = through or maximum or 0
    rows = db.execute(
        query.where(CommerceRefund.id > after, CommerceRefund.id <= through)
        .order_by(CommerceRefund.id)
        .limit(limit + 1)
    ).all()
    return {
        "total": total,
        "through": through,
        "next_after": rows[limit - 1][0].id if len(rows) > limit else None,
        "items": [
            dict(
                order_no=number,
                refund_no=row.refund_no,
                amount_cents=row.amount_cents,
                completed_at=iso(row.completed_at),
                status="pending",
            )
            for row, number in rows[:limit]
        ],
    }


def action(refund_no):
    # One immutable administrative receipt per refund, found via audit_logs.action.
    return "commerce.refund.reconciled." + refund_no


def receipt(db, refund_no):
    row = db.scalar(select(Audit).where(Audit.action == action(refund_no)))
    if row is None:
        raise ApiError(404, 40401, "尚无核销回执")
    return dict(
        json.loads(row.detail),
        status="resolved",
        actor_id=row.actor_id,
        reviewed_at=iso(row.created_at),
        receipt_id=row.id,
    )


def resolve(db, admin, refund_no, body):
    refund, order, _ = commerce._lock_refund(db, refund_no)
    if (
        refund.status != "success"
        or order.order_no != body.order_no
        or refund.user_id != order.user_id
        or refund.amount_cents != body.amount_cents
        or order.product_snapshot.get("kind") != "membership"
    ):
        raise ApiError(409, 40901, "退款与原订单不符，请刷新核对")
    details = dict(body.model_dump(), refund_no=refund_no)
    existing = db.scalar(select(Audit.id).where(Audit.action == action(refund_no)))
    if existing:
        prior = receipt(db, refund_no)
        if (
            refund.membership_review_required
            or prior["actor_id"] != admin.id
            or any(prior[key] != value for key, value in details.items())
        ):
            raise ApiError(409, 40901, "该退款已核销，请查询原回执")
        return None
    if not refund.membership_review_required:
        raise ApiError(409, 40901, "该退款不属于会员待核")

    entries = db.execute(
        select(
            CommerceLedger.order_id,
            CommerceLedger.account,
            CommerceLedger.direction,
            CommerceLedger.amount_cents,
        )
        .where(CommerceLedger.refund_id == refund.id)
        .limit(2)
    ).all()
    if entries != [(order.id, "cash", "debit", refund.amount_cents)] or not refund.completed_at:
        raise ApiError(409, 40901, "退款流水不唯一或不完整，请人工核对")
    refund.membership_review_required = False
    return refund.user_id, json.dumps(details, ensure_ascii=False)
