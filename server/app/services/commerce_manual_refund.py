"""Validate offline evidence under order and buyer locks. Never transfer funds."""

import re

from sqlalchemy import select

from ..errors import ApiError
from ..models.ai import AIWalletBucket
from ..models.commerce import CommerceOrder
from ..models.operations import CommerceManualLedger, GiftReceipt
from ..models.system import Audit
from .billing import is_legacy_permanent

PENDING_REVIEW = "commerce.manual.membership_pending"
CLOSED_REVIEW_PREFIX = "commerce.manual.membership_closed."


def manual_source(order):
    # The 32-character source must hold "manual:" and the entire MO number.
    # Never truncate a restored number or accept an online order as manual.
    if not re.fullmatch(r"MO\S{1,23}", order.order_no or ""):
        _reject()
    return "manual:" + order.order_no


def _owns_grant(order, buyer, now):
    return (
        not is_legacy_permanent(buyer)
        and buyer.vip_until is not None
        and buyer.vip_until > now
        and getattr(buyer, "vip_source_order_no", None) == manual_source(order)
    )


def require_original_grant(db, order, buyer, receipt, evidence, now):
    """Reject before changing a receipt, the order, the ledger or membership."""
    days = _verify_original(db, order, buyer, receipt, evidence, now)
    if not _owns_grant(order, buyer, now) or _has_refund(receipt):
        _reject()
    return days


def record_unresolved(db, order, buyer, receipt, evidence, now, actor_id):
    """Explicit, already-paid evidence only. Keep the order, ledger and buyer intact.

    Caller holds all three locks and commits the pending audit and receipt together.
    An existing receipt can be replayed only by its original actor.
    """
    _verify_original(db, order, buyer, receipt, evidence, now)
    if _has_refund(receipt):
        if (
            receipt.refunded_at is not None
            and receipt.refunded_by == actor_id
            and receipt.refund_reference == evidence.refund_reference
            and receipt.refund_note == evidence.note
        ):
            return False
        _reject()
    if _owns_grant(order, buyer, now):
        _reject()
    receipt.refund_reference = evidence.refund_reference
    receipt.refunded_at = now
    receipt.refunded_by = actor_id
    receipt.refund_note = evidence.note
    return True


def _has_refund(receipt):
    return any(
        value is not None
        for value in (
            receipt.refund_reference,
            receipt.refunded_at,
            receipt.refunded_by,
            receipt.refund_note,
        )
    )


def _check_conflicting_history(db, order, receipt):
    # A manual order grants either membership or tokens. A matching token
    # bucket contradicts the sale even if restored under another buyer.
    if (
        db.scalar(
            select(AIWalletBucket.id)
            .where(AIWalletBucket.grant_key == manual_source(order))
            .limit(1)
        )
        is not None
    ):
        _reject()

    number = order.order_no
    # A restored online order may itself carry an MO number. Neither source
    # can be inferred from the prefix when both claim the same identifier.
    if db.scalar(select(CommerceOrder.id).where(CommerceOrder.order_no == number)) is not None:
        _reject()
    # A gift and a paid grant cannot both own this number. A partial
    # restore can leave either the receipt or the gift audit on its own.
    if db.scalar(select(GiftReceipt.request_id).where(GiftReceipt.order_no == number)) is not None:
        _reject()
    # An incomplete restore can leave an audit without the corresponding
    # receipt fields. Never turn that discrepancy into a second reversal.
    same_order = Audit.detail == number
    conflict = same_order & Audit.action.in_(
        (
            "commerce.manual.cancel",
            "admin.commerce.manual.reject",
            "admin.commerce.manual.close",
            "admin.commerce.manual.gift",
            "admin.commerce.manual.refund",
            "admin.commerce.manual.unfulfilled_refund",
        )
    )
    if not _has_refund(receipt):
        conflict |= (same_order & (Audit.action == PENDING_REVIEW)) | (
            Audit.action == CLOSED_REVIEW_PREFIX + number
        )
    if db.scalar(select(Audit.id).where(conflict).limit(1)) is not None:
        _reject()


def _verify_original(db, order, buyer, receipt, evidence, now):
    snapshot = order.product_snapshot
    if not isinstance(snapshot, dict):
        _reject()
    # Reconcile the frozen sale, never today's catalogue or a reconstructed price.
    price = snapshot.get("price_cents")
    days = snapshot.get("days")
    if (
        order.source != "manual"
        or order.status != "fulfilled"
        or order.user_id != buyer.id
        or type(snapshot.get("id")) is not int
        or snapshot["id"] != order.product_id
        or type(price) is not int
        or price != order.amount_cents + order.discount_cents
        or order.amount_cents <= 0
        or order.currency != "CNY"
        or snapshot.get("currency") != order.currency
        or order.created_at is None
        or order.confirmed_at is None
        or order.fulfilled_at is None
        or not order.created_at <= order.confirmed_at <= order.fulfilled_at <= now
        or order.cancelled_at is not None
        or snapshot.get("kind") != "membership"
        or type(days) is not int
        or not 1 <= days <= 3650
        or receipt is None
        or receipt.order_id != order.id
        or receipt.user_id != buyer.id
        or not getattr(receipt, "confirmed_at", None)
        or not order.confirmed_at <= receipt.confirmed_at <= order.fulfilled_at
        or (
            receipt.refunded_at is not None and not order.fulfilled_at <= receipt.refunded_at <= now
        )
        or getattr(receipt, "payment_channel", None) not in {"wechat", "alipay", "bank", "cash"}
        or not re.fullmatch(r"[A-Za-z0-9._:-]{1,80}", receipt.payment_reference or "")
        or receipt.amount_cents != order.amount_cents
        or receipt.currency != order.currency
        or evidence is None
        or evidence.refund_completed is not True
        or getattr(evidence, "payment_reference", None) != receipt.payment_reference
        or evidence.amount_cents != order.amount_cents
        or evidence.currency != order.currency
        or not re.fullmatch(r"[A-Za-z0-9._:-]{1,80}", evidence.refund_reference or "")
        or not evidence.note.strip()
    ):
        _reject()

    ledger = CommerceManualLedger
    entries = db.execute(
        select(
            ledger.account, ledger.direction, ledger.amount_cents, ledger.units, ledger.created_at
        )
        .where(ledger.order_id == order.id)
        .order_by(ledger.account)
        .limit(3)
    ).all()
    if [row[:4] for row in entries] != [
        ("cash", "credit", order.amount_cents, 0),
        ("membership", "credit", order.amount_cents, days),
    ]:
        _reject()
    # Both credits must already exist when the offline refund is recorded.
    # A later review must not legitimize a credit posted after that refund.
    cutoff = receipt.refunded_at or now
    if any(
        row.created_at is None or not receipt.confirmed_at <= row.created_at <= cutoff
        for row in entries
    ):
        _reject()
    _check_conflicting_history(db, order, receipt)
    return days


def _reject():
    raise ApiError(409, 40901, "原实收、退款凭证或会员来源无法核实，请人工对账，勿再次转账")
