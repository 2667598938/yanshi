"""Validate the original manual credit before recording an unused Token reversal."""

from sqlalchemy import select

from ..errors import ApiError
from ..models import Audit
from ..models.ai import AIWalletBucket, AIWalletEvent, AIWalletRun
from ..models.operations import CommerceManualLedger
from ..time import utcnow


def conflict():
    raise ApiError(409, 40901, "原额度、收款或冲销记录待核，请保留原凭证并人工对账，勿再次转账")


def _verify_events(db, bucket, units):
    # An untouched balance or matched reserve/release pairs are safe. Never
    # trust a restored balance that masks consumption or an earlier reversal.
    event = AIWalletEvent
    rows = db.execute(
        select(
            event.kind,
            event.actor_id,
            event.run_id,
            event.available_delta,
            event.reserved_delta,
            AIWalletRun.user_id,
            AIWalletRun.state,
            AIWalletRun.finished_at,
        )
        .outerjoin(AIWalletRun, AIWalletRun.id == event.run_id)
        .where(event.bucket_id == bucket.id)
        .order_by(event.id)
    )
    if next(rows, None) != ("grant", bucket.user_id, None, units, 0, None, None, None):
        conflict()
    held = {}
    for kind, actor, run, available, reserved, owner, state, finished in rows:
        if (
            actor != bucket.user_id
            or owner != bucket.user_id
            or state not in {"failed", "canceled", "interrupted", "succeeded"}
            or finished is None
            or available != -reserved
        ):
            conflict()
        if kind == "reserve" and 0 < reserved <= units:
            held[run] = reserved
        elif kind == "release" and available > 0 and held.get(run) == available:
            del held[run]
        else:
            conflict()
    if held:
        conflict()


def unused_bucket(db, order):
    """Caller holds the order and buyer locks through the transition and audit."""
    snapshot = order.product_snapshot
    units = snapshot.get("token_units")
    price = snapshot.get("price_cents")
    if (
        type(units) is not int
        or units <= 0
        or type(price) is not int
        or price != order.amount_cents + order.discount_cents
        or order.amount_cents <= 0
        or snapshot.get("currency") != order.currency
        or order.currency != "CNY"
        or type(snapshot.get("id")) is not int
        or snapshot["id"] != order.product_id
        or order.confirmed_at is None
        or order.fulfilled_at is None
        or not order.created_at <= order.confirmed_at <= order.fulfilled_at <= utcnow()
        or order.cancelled_at is not None
    ):
        conflict()

    ledger = CommerceManualLedger
    postings = db.execute(
        select(ledger.account, ledger.direction, ledger.amount_cents, ledger.units)
        .where(ledger.order_id == order.id)
        .order_by(ledger.account)
        .limit(3)
        .with_for_update()
    ).all()
    if postings != [
        ("cash", "credit", order.amount_cents, 0),
        ("token", "credit", order.amount_cents, units),
    ]:
        conflict()
    if (
        db.scalar(
            select(Audit.id)
            .where(Audit.action == "admin.commerce.manual.refund", Audit.detail == order.order_no)
            .limit(1)
        )
        is not None
    ):
        conflict()

    # The uniqueness constraint includes user_id. A second owner with the
    # same order reference is conflicting evidence, even for a full balance.
    buckets = db.scalars(
        select(AIWalletBucket)
        .where(AIWalletBucket.grant_key == f"manual:{order.order_no}")
        .order_by(AIWalletBucket.id)
        .limit(2)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    if len(buckets) != 1:
        conflict()
    bucket = buckets[0]
    if (
        bucket.user_id != order.user_id
        or bucket.scope != "general"
        or bucket.reserved
        or bucket.available != units
    ):
        conflict()
    _verify_events(db, bucket, units)
    return bucket
