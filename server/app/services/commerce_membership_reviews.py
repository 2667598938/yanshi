"""Cash is already final. Resolving a case never changes money or membership."""

import json

from sqlalchemy import func, literal, select

from ..errors import ApiError
from ..models import Audit, CommerceLedger, CommerceOrder, CommercePayment, CommerceRefund
from ..schemas.commerce import MembershipResolution
from ..serializers import iso
from ..time import utcnow
from . import commerce

CLOSED = commerce.MEMBERSHIP_RECONCILED
REVIEW = commerce.MEMBERSHIP_REVIEW


def action(refund_no):
    return CLOSED + refund_no


class _RecordedResolution(MembershipResolution):
    refund_no: str


def _cases(refund_no):
    # Aggregate independently so duplicate evidence cannot multiply a page
    # or make two different receipts look like a single authorization.
    review = select(
        Audit.detail.label("number"),
        func.count().label("reviews"),
        func.min(Audit.user_id).label("owner"),
        func.min(Audit.created_at).label("registered_at"),
    ).where(Audit.action == REVIEW)
    closed = select(
        Audit.action,
        func.count().label("closures"),
        func.min(Audit.id).label("receipt_id"),
    )
    if refund_no:
        review = review.where(Audit.detail == refund_no)
        closed = closed.where(Audit.action == action(refund_no))
    else:
        closed = closed.where(Audit.action.startswith(CLOSED, autoescape=True))
    review = review.group_by(Audit.detail).subquery()
    closed = closed.group_by(Audit.action).subquery()

    refund, order, entry = CommerceRefund, CommerceOrder, CommerceLedger
    # Count every apparent original before checking its fields. A second
    # paid row with a different amount still makes the settlement ambiguous.
    payment = CommercePayment
    original = (
        select(func.min(payment.id))
        .where(payment.order_id == order.id, payment.status.in_(("paid", "refunded")))
        .having(func.count() == 1)
        .correlate(order)
        .scalar_subquery()
    )
    postings = select(func.count(entry.id)).where(entry.refund_id == refund.id)
    cash = select(entry.id).where(
        entry.refund_id == refund.id,
        entry.order_id == order.id,
        entry.account == "cash",
        entry.direction == "debit",
        entry.amount_cents == refund.amount_cents,
        entry.units == 0,
    )
    total = select(func.sum(entry.amount_cents)).where(
        entry.order_id == order.id, entry.account == "cash", entry.direction == "debit"
    )
    # A queue read may inspect many already resolved cases. Project only
    # settlement evidence, without building three ORM entities per refund.
    query = (
        select(
            refund.id,
            refund.refund_no,
            refund.status,
            refund.membership_review_required,
            refund.user_id,
            refund.amount_cents,
            refund.provider_refund_no,
            refund.completed_at,
            order.order_no,
            order.user_id.label("buyer_id"),
            order.product_snapshot,
            order.amount_cents.label("order_cents"),
            order.refunded_cents,
            order.created_at.label("ordered_at"),
            order.payment_status,
            order.paid_at,
            order.currency,
            payment.verified_at,
            payment.amount_cents.label("paid_cents"),
            payment.currency.label("paid_currency"),
            payment.provider_trade_no,
            Audit.id.label("receipt_id"),
            Audit.actor_id,
            Audit.user_id.label("receipt_user_id"),
            Audit.detail,
            Audit.created_at.label("reviewed_at"),
            review.c.reviews,
            review.c.owner,
            review.c.registered_at,
            closed.c.closures,
            postings.scalar_subquery().label("postings"),
            cash.exists().label("cash_matches"),
            total.scalar_subquery().label("debited"),
        )
        .select_from(refund)
        .join(order, order.id == refund.order_id)
        .outerjoin(payment, payment.id == original)
        .outerjoin(review, review.c.number == refund.refund_no)
        .outerjoin(closed, closed.c.action == literal(CLOSED) + refund.refund_no)
        .outerjoin(Audit, Audit.id == closed.c.receipt_id)
        .where(
            ((refund.status == "success") & refund.membership_review_required.is_(True))
            | review.c.reviews.is_not(None)
            | closed.c.closures.is_not(None)
        )
    )
    if refund_no:
        query = query.where(refund.refund_no == refund_no)
    return query


def _proven(case, now):
    return (
        case.status == "success"
        and case.user_id == case.buyer_id
        and isinstance(case.product_snapshot, dict)
        and case.product_snapshot.get("kind") == "membership"
        and case.reviews == 1
        and case.owner == case.buyer_id
        and case.registered_at <= now
        and case.payment_status == "paid"
        and case.verified_at is not None
        and case.ordered_at <= case.verified_at == case.paid_at
        and case.paid_currency == case.currency == "CNY"
        and case.paid_cents == case.order_cents
        and bool((case.provider_trade_no or "").strip())
        and case.postings == 1
        and case.cash_matches
        and 0 < case.amount_cents <= case.refunded_cents <= case.order_cents
        and case.debited == case.refunded_cents
        and bool((case.provider_refund_no or "").strip())
        and case.completed_at is not None
        and case.verified_at <= case.completed_at <= now
    )


def _verified_record(case, now):
    if (
        case.membership_review_required
        or case.closures != 1
        or not _proven(case, now)
        or case.receipt_id is None
        or case.actor_id is None
        or case.receipt_user_id != case.buyer_id
        or not max(case.completed_at, case.registered_at) <= case.reviewed_at <= now
    ):
        return None
    try:
        record = _RecordedResolution.model_validate_json(case.detail)
    except ValueError:
        return None
    if (
        record.refund_no != case.refund_no
        or record.order_no != case.order_no
        or record.amount_cents != case.amount_cents
    ):
        return None
    return record


def _resolution(case, now):
    record = _verified_record(case, now)
    if record is None:
        return None
    return dict(
        record.model_dump(),
        status="resolved",
        actor_id=case.actor_id,
        reviewed_at=iso(case.reviewed_at),
        receipt_id=case.receipt_id,
    )


def pending(db, order_no, refund_no, after, through, limit):
    if bool(after) != bool(through) or after > through:
        raise ApiError(400, 40001, "无效的待核分页参数")
    query = _cases(refund_no)
    if order_no:
        query = query.where(CommerceOrder.order_no == order_no)
    if through:
        query = query.where(CommerceRefund.id <= through)
    # A restore can break the evidence after the stored flag was cleared.
    # Count before pagination without repairing the flag or the ledger.
    query = query.order_by(CommerceRefund.id).execution_options(yield_per=128)
    now = utcnow()
    total = maximum = 0
    items = []
    last_id = next_after = None
    for row in db.execute(query):
        if _verified_record(row, now) is not None:
            continue
        total += 1
        maximum = row.id
        if row.id <= after:
            continue
        if len(items) == limit:
            next_after = last_id
            continue
        items.append(
            dict(
                order_no=row.order_no,
                refund_no=row.refund_no,
                amount_cents=row.amount_cents,
                completed_at=iso(row.completed_at),
                status="pending",
            )
        )
        last_id = row.id
    return dict(total=total, through=through or maximum, next_after=next_after, items=items)


def _conflict():
    raise ApiError(
        409,
        40901,
        "原退款凭证或会员核销审计无法核实，仍待核，请人工对账，勿再次转账",
        detail="membership_review_required",
    )


def receipt(db, refund_no):
    case = db.execute(_cases(refund_no)).one_or_none()
    if case is None:
        if db.scalar(select(Audit.id).where(Audit.action == action(refund_no)).limit(1)):
            _conflict()
        raise ApiError(404, 40401, "尚无核销回执")
    if not case.closures and case.membership_review_required:
        raise ApiError(404, 40401, "尚无核销回执")
    result = _resolution(case, utcnow())
    if result is None:
        _conflict()
    return result


def resolve(db, admin, refund_no, body):
    try:
        refund, order, _ = commerce._lock_refund(db, refund_no)
    except ApiError as exc:
        # The refund lock can reject a broken original payment before the
        # case is read. Keep the same reconciliation warning as receipt().
        if exc.status == 409 and db.execute(_cases(refund_no)).first() is not None:
            _conflict()
        raise
    case = db.execute(_cases(refund_no)).one_or_none()
    if case is None:
        raise ApiError(409, 40901, "该退款不属于会员待核")
    details = dict(body.model_dump(), refund_no=refund_no)
    now = utcnow()
    if case.closures:
        prior = _resolution(case, now)
        if prior is None:
            _conflict()
        if prior["actor_id"] != admin.id or any(
            prior[key] != value for key, value in details.items()
        ):
            raise ApiError(409, 40901, "该退款已核销，请查询原回执")
        return None
    if not refund.membership_review_required or not _proven(case, now):
        _conflict()
    if order.order_no != body.order_no or refund.amount_cents != body.amount_cents:
        raise ApiError(409, 40901, "退款与原订单不符，请刷新核对")
    refund.membership_review_required = False
    return refund.user_id, json.dumps(details, ensure_ascii=False)
