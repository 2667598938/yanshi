"""Validate a previously completed offline refund. Never initiate a transfer."""

from sqlalchemy import select

from ..errors import ApiError
from ..models.operations import CommerceManualLedger
from .billing import is_legacy_permanent


def manual_source(order):
    # Online grants store the YS order number. Never reuse their namespace.
    return "manual:" + order.order_no


def require_original_grant(db, order, buyer, receipt, evidence, now):
    """Caller holds the order and buyer locks. Reject before any financial write."""
    snapshot = order.product_snapshot or {}
    days = snapshot.get("days")
    if (
        order.source != "manual"
        or order.status != "fulfilled"
        or order.user_id != buyer.id
        or order.amount_cents <= 0
        or not order.confirmed_at
        or not order.fulfilled_at
        or order.cancelled_at is not None
        or snapshot.get("kind") != "membership"
        or type(days) is not int
        or days <= 0
        or is_legacy_permanent(buyer)
        or not buyer.vip_until
        or buyer.vip_until <= now
        or getattr(buyer, "vip_source_order_no", None) != manual_source(order)
        or receipt is None
        or receipt.order_id != order.id
        or receipt.user_id != buyer.id
        or not receipt.payment_reference.strip()
        or receipt.amount_cents != order.amount_cents
        or receipt.currency != order.currency
        or any(
            value is not None
            for value in (
                receipt.refund_reference,
                receipt.refunded_at,
                receipt.refunded_by,
                receipt.refund_note,
            )
        )
        or evidence is None
        or evidence.refund_completed is not True
        or evidence.amount_cents != order.amount_cents
        or evidence.currency != order.currency
        or not evidence.refund_reference.strip()
        or not evidence.note.strip()
    ):
        _reject()

    ledger = CommerceManualLedger
    entries = db.execute(
        select(ledger.account, ledger.direction, ledger.amount_cents, ledger.units)
        .where(ledger.order_id == order.id)
        .order_by(ledger.account)
        .limit(3)
    ).all()
    if entries != [
        ("cash", "credit", order.amount_cents, 0),
        ("membership", "credit", order.amount_cents, days),
    ]:
        _reject()
    return days


def _reject():
    raise ApiError(409, 40901, "原实收、退款凭证或会员来源无法核实，请人工对账，勿再次转账")
