"""Pending manual receipts. Never initiates a transfer or calls a payment provider."""

import re

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..errors import ApiError
from ..models.ai import AIWalletBucket
from ..models.operations import CommerceManualLedger, ManualCashReceipt
from ..models.system import Audit
from ..serializers import iso
from ..time import utcnow
from . import coupon

UNFULFILLED_REFUND = "admin.commerce.manual.unfulfilled_refund"
CONFIRM = "admin.commerce.manual.confirm"
RECONCILE = "admin.commerce.manual.reconcile"
FULFILL = "admin.commerce.manual.fulfill"


def _review():
    raise ApiError(409, 40901, "人工收退款凭证或权益状态待核，请人工对账，勿再次转账")


def _refund_audits(db, order):
    return db.scalars(
        select(Audit)
        .where(
            Audit.detail == order.order_no,
            Audit.action.in_((UNFULFILLED_REFUND, "admin.commerce.manual.refund")),
        )
        .limit(2)
    ).all()


def _has_fulfillment_or_audit(db, order, *other_actions):
    # A partial restore may leave an audit even when postings and receipts
    # are gone. This is evidence to stop, never authority to reconstruct them.
    return (
        db.scalar(
            select(CommerceManualLedger.id)
            .where(CommerceManualLedger.order_id == order.id)
            .limit(1)
        )
        is not None
        or db.scalar(
            select(AIWalletBucket.id)
            .where(AIWalletBucket.grant_key == "manual:" + order.order_no)
            .limit(1)
        )
        is not None
        or db.scalar(
            select(Audit.id)
            .where(Audit.action.in_((FULFILL, *other_actions)), Audit.detail == order.order_no)
            .limit(1)
        )
        is not None
    )


def require_unpaid(db, order):
    if (
        order.confirmed_at is not None
        or order.fulfilled_at is not None
        or db.get(ManualCashReceipt, order.id) is not None
        or _has_fulfillment_or_audit(db, order, CONFIRM, RECONCILE)
        or _refund_audits(db, order)
    ):
        _review()


def confirm(db, order, actor_id, evidence):
    if order.source != "manual":
        _review()
    if not order.amount_cents and evidence is None:
        return
    if evidence is None or not evidence.received:
        raise ApiError(400, 40001, "须核对并提交独立到账凭证")
    if (order.amount_cents, order.currency) != (evidence.amount_cents, evidence.currency):
        _review()
    db.add(
        ManualCashReceipt(
            order_id=order.id,
            user_id=order.user_id,
            confirmed_by=actor_id,
            confirmed_at=utcnow(),
            amount_cents=evidence.amount_cents,
            currency=evidence.currency,
            payment_channel=evidence.channel,
            payment_reference=evidence.reference,
        )
    )
    try:
        db.flush()
    except IntegrityError as exc:
        raise ApiError(409, 40901, "收款凭证重复或冲突，请人工核对") from exc


def reconcile(db, order, actor_id, evidence):
    """Record an independent verification, never infer payment from legacy status."""
    if (
        order.status != "confirmed"
        or order.confirmed_at is None
        or order.fulfilled_at is not None
        or order.cancelled_at is not None
        or _has_fulfillment_or_audit(db, order, RECONCILE)
        or db.get(ManualCashReceipt, order.id) is not None
        or _refund_audits(db, order)
    ):
        _review()
    confirm(db, order, actor_id, evidence)


def _matches(row, order):
    return (
        row is not None
        and order.source == "manual"
        and order.confirmed_at is not None
        and row.confirmed_at is not None
        and order.confirmed_at <= row.confirmed_at <= utcnow()
        and row.payment_channel in {"wechat", "alipay", "bank", "cash"}
        and re.fullmatch(r"[A-Za-z0-9._:-]{1,80}", row.payment_reference or "")
        and row.user_id == order.user_id
        and row.amount_cents == order.amount_cents
        and row.currency == order.currency
    )


def require_fulfillable(db, order):
    if (order.source == "manual" and order.amount_cents) or db.get(
        ManualCashReceipt, order.id
    ) is not None:
        pending(db, order)
    elif order.source == "manual" and (
        order.cancelled_at is not None
        or _has_fulfillment_or_audit(db, order, RECONCILE)
        or _refund_audits(db, order)
    ):
        # Zero payable orders do not require a receipt, but cannot bypass history.
        _review()


def pending(db, order):
    row = db.get(ManualCashReceipt, order.id)
    if (
        not _matches(row, order)
        or order.status != "confirmed"
        or order.fulfilled_at is not None
        or order.cancelled_at is not None
        or row.refund_reference is not None
        or row.refunded_at is not None
        or row.refunded_by is not None
        or row.refund_note is not None
        or _has_fulfillment_or_audit(db, order)
        or _refund_audits(db, order)
    ):
        _review()
    return row


def _require_unfulfilled_refund(db, order, row):
    # Never reconstruct a missing refund from the order status or a single audit.
    audits = _refund_audits(db, order)
    if (
        order.fulfilled_at is not None
        or row.refunded_at is None
        or row.refunded_at != order.cancelled_at
        or row.refunded_by is None
        or row.refunded_by != order.reviewer_id
        or not re.fullmatch(r"[A-Za-z0-9._:-]{1,80}", row.refund_reference or "")
        or not (row.refund_note or "").strip()
        or len(audits) != 1
        or audits[0].action != UNFULFILLED_REFUND
        or audits[0].actor_id != row.refunded_by
        or audits[0].user_id != order.user_id
        or not row.confirmed_at <= row.refunded_at <= audits[0].created_at <= utcnow()
        or _has_fulfillment_or_audit(db, order)
    ):
        _review()


def view(db, order):
    row = db.get(ManualCashReceipt, order.id)
    if not _matches(row, order):
        _review()
    if order.fulfilled_at is None:
        if order.status == "refunded":
            _require_unfulfilled_refund(db, order, row)
        else:
            pending(db, order)
    elif order.status not in {"fulfilled", "refunded"} or any(
        entry.action == UNFULFILLED_REFUND for entry in _refund_audits(db, order)
    ):
        _review()
    return dict(
        order_no=order.order_no,
        status=order.status,
        amount_cents=row.amount_cents,
        currency=row.currency,
        payment_channel=row.payment_channel,
        payment_reference=row.payment_reference,
        confirmed_by=row.confirmed_by,
        confirmed_at=iso(row.confirmed_at),
        unfulfilled_refund_reference=row.refund_reference,
        unfulfilled_refunded_by=row.refunded_by,
        unfulfilled_refunded_at=iso(row.refunded_at),
    )


def record_refund(db, order, actor_id, body):
    """Caller holds the order lock. Only record evidence of an already completed refund."""
    if not body.refund_completed:
        raise ApiError(400, 40001, "只能登记已完成的线下退款")
    row = db.get(ManualCashReceipt, order.id, with_for_update=True, populate_existing=True)
    if (
        not _matches(row, order)
        or row.payment_reference != body.payment_reference
        or row.amount_cents != body.amount_cents
        or row.currency != body.currency
        or order.fulfilled_at is not None
    ):
        _review()
    if order.status == "refunded":
        _require_unfulfilled_refund(db, order, row)
        if (
            row.refunded_by == actor_id
            and row.refund_reference == body.refund_reference
            and row.refund_note == body.note
        ):
            return False
        _review()
    pending(db, order)
    coupon.retain(db, order)
    coupon.release(db, order.order_no)
    row.refunded_at = utcnow()
    row.refund_reference = body.refund_reference
    row.refunded_by = actor_id
    row.refund_note = body.note
    order.status = "refunded"
    order.cancelled_at = row.refunded_at
    order.reviewer_id = actor_id
    try:
        db.flush()
    except IntegrityError as exc:
        raise ApiError(409, 40901, "线下退款凭证冲突，请核对原订单") from exc
    return True
