"""Cash is already final. Resolving a case never changes money or membership."""

import json

from sqlalchemy import func, select

from ..errors import ApiError
from ..models import Audit, CommerceLedger, CommerceOrder, CommerceRefund
from ..schemas.commerce import MembershipResolution
from ..serializers import iso
from ..time import utcnow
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


class _RecordedResolution(MembershipResolution):
    refund_no: str


def receipt(db, refund_no):
    # A matching action alone cannot prove which refund was reviewed. Read
    # the audit and its settlement together, both for GET and for retries.
    rows = db.execute(
        select(Audit, CommerceRefund, CommerceOrder)
        .select_from(Audit)
        .outerjoin(CommerceRefund, CommerceRefund.refund_no == refund_no)
        .outerjoin(CommerceOrder, CommerceOrder.id == CommerceRefund.order_id)
        .where(Audit.action == action(refund_no))
        .limit(2)
    ).all()
    if not rows:
        raise ApiError(404, 40401, "尚无核销回执")
    message = "会员核销回执与原退款无法核实，请人工对账，勿再次转账"
    row, refund, order = rows[0]
    if (
        len(rows) != 1
        or refund is None
        or order is None
        or row.actor_id is None
        or row.user_id != order.user_id
        or refund.user_id != order.user_id
        or refund.status != "success"
        or refund.membership_review_required
        or not refund.completed_at
        or not refund.completed_at <= row.created_at <= utcnow()
        or not isinstance(order.product_snapshot, dict)
        or order.product_snapshot.get("kind") != "membership"
    ):
        raise ApiError(409, 40901, message)
    try:
        record = _RecordedResolution.model_validate_json(row.detail)
    except ValueError as exc:
        raise ApiError(409, 40901, message) from exc
    if (
        record.refund_no != refund.refund_no
        or record.order_no != order.order_no
        or record.amount_cents != refund.amount_cents
    ):
        raise ApiError(409, 40901, message)
    return dict(
        record.model_dump(),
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
        or not isinstance(order.product_snapshot, dict)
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

    # After the flag is cleared, the original audit still prevents another
    # refund from reclaiming this term. Never infer or recreate that evidence.
    owners = db.scalars(
        select(Audit.user_id)
        .where(
            Audit.action == "commerce.refund.membership_review",
            Audit.detail == refund.refund_no,
        )
        .limit(2)
    ).all()
    if owners != [order.user_id]:
        raise ApiError(409, 40901, "原会员待核记录无法核实，请人工对账，勿再次转账")

    entries = db.execute(
        select(
            CommerceLedger.order_id,
            CommerceLedger.account,
            CommerceLedger.direction,
            CommerceLedger.amount_cents,
            CommerceLedger.units,
        )
        .where(CommerceLedger.refund_id == refund.id)
        .limit(2)
    ).all()
    if (
        entries != [(order.id, "cash", "debit", refund.amount_cents, 0)]
        or not 0 < refund.amount_cents <= order.refunded_cents <= order.amount_cents
        or not (refund.provider_refund_no or "").strip()
        or not refund.completed_at
        or refund.completed_at > utcnow()
    ):
        raise ApiError(409, 40901, "原退款凭证或现金流水无法核实，请人工对账，勿再次转账")
    refund.membership_review_required = False
    return refund.user_id, json.dumps(details, ensure_ascii=False)
