"""Pending manual receipts. Never initiates a transfer or calls a payment provider."""

import re

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..errors import ApiError
from ..models.ai import AIWalletBucket
from ..models.operations import CommerceManualLedger, ManualCashReceipt
from ..serializers import iso
from ..time import utcnow
from . import coupon


def _review():
    raise ApiError(409, 40901, "人工收款凭证或权益状态异常，请人工核对")


def _has_entries(db, order):
    return (
        db.scalar(
            select(CommerceManualLedger.id)
            .where(CommerceManualLedger.order_id == order.id)
            .limit(1)
        )
        is not None
    )


def require_unpaid(db, order):
    if (
        order.confirmed_at is not None
        or order.fulfilled_at is not None
        or db.get(ManualCashReceipt, order.id) is not None
        or _has_entries(db, order)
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
        or _has_entries(db, order)
        or db.get(ManualCashReceipt, order.id) is not None
        or db.scalar(
            select(AIWalletBucket.id)
            .where(AIWalletBucket.grant_key == "manual:" + order.order_no)
            .limit(1)
        )
        is not None
    ):
        _review()
    confirm(db, order, actor_id, evidence)


def _matches(row, order):
    return (
        row is not None
        and order.source == "manual"
        and order.confirmed_at is not None
        and row.user_id == order.user_id
        and row.amount_cents == order.amount_cents
        and row.currency == order.currency
    )


def require_fulfillable(db, order):
    if (order.source == "manual" and order.amount_cents) or db.get(
        ManualCashReceipt, order.id
    ) is not None:
        pending(db, order)


def pending(db, order):
    row = db.get(ManualCashReceipt, order.id)
    # Reject invalid evidence before fulfillment or a new refund. Keep
    # historical receipts readable and completed refunds replayable.
    if (
        not _matches(row, order)
        or row.payment_channel not in {"wechat", "alipay", "bank", "cash"}
        or not re.fullmatch(r"[A-Za-z0-9._:-]{1,80}", row.payment_reference or "")
        or row.confirmed_at is None
        or not order.confirmed_at <= row.confirmed_at <= utcnow()
        or order.status != "confirmed"
        or order.fulfilled_at is not None
        or order.cancelled_at is not None
        or row.refund_reference is not None
        or row.refunded_at is not None
        or row.refunded_by is not None
        or row.refund_note is not None
        or _has_entries(db, order)
    ):
        _review()
    return row


def view(db, order):
    row = db.get(ManualCashReceipt, order.id)
    if not _matches(row, order):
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
    row = db.get(ManualCashReceipt, order.id)
    if (
        not _matches(row, order)
        or row.amount_cents != body.amount_cents
        or row.currency != body.currency
        or order.fulfilled_at is not None
    ):
        _review()
    if order.status == "refunded":
        if (
            row.refunded_at
            and order.cancelled_at == row.refunded_at
            and not _has_entries(db, order)
            and row.refunded_by == actor_id
            and row.refund_reference == body.refund_reference
            and row.refund_note == body.note
        ):
            return False
        _review()
    pending(db, order)
    if (
        db.scalar(
            select(AIWalletBucket.id)
            .where(AIWalletBucket.grant_key == "manual:" + order.order_no)
            .limit(1)
        )
        is not None
    ):
        _review()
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
