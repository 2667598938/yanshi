"""Validate the original manual credit before recording an unused Token reversal."""

from sqlalchemy import select

from ..errors import ApiError
from ..models import Audit
from ..models.ai import AIWalletBucket, AIWalletEvent, AIWalletRun
from ..models.operations import CommerceManualLedger
from ..time import utcnow


def conflict():
    raise ApiError(409, 40901, "原额度、收款或冲销记录待核，请保留原凭证并人工对账，勿再次转账")


def _event_rows(db, bucket):
    event = AIWalletEvent
    return db.execute(
        select(
            event.kind,
            event.actor_id,
            event.run_id,
            event.available_delta,
            event.reserved_delta,
        )
        .where(event.bucket_id == bucket.id)
        .order_by(event.id)
    )


def _verify_allocation(row, bucket_id, reserved):
    # ai_wallet.finish debits allocations in order. A charge against earlier
    # buckets is compatible with a full release of this one.
    if (
        row.state not in {"failed", "canceled", "interrupted", "succeeded"}
        or row.finished_at is None
        or not isinstance(row.allocation, list)
        or type(row.quoted_max) is not int
        or type(row.debited) is not int
        or row.debited < 0
        or (row.state != "succeeded" and row.debited != 0)
    ):
        conflict()
    total = 0
    seen = set()
    for entry in row.allocation:
        if not isinstance(entry, dict):
            conflict()
        source = entry.get("bucket_id")
        amount = entry.get("units")
        if (
            type(source) is not int
            or source <= 0
            or source in seen
            or type(amount) is not int
            or amount <= 0
        ):
            conflict()
        if source == bucket_id and (amount != reserved or row.debited > total):
            conflict()
        seen.add(source)
        total += amount
    if bucket_id not in seen or total != row.quoted_max:
        conflict()


def _verify_runs(db, bucket, holds):
    # Start from the buyer's runs as well. Joining only the bucket events
    # would miss a consumed allocation if the entire event pair was lost.
    runs = (
        select(
            AIWalletRun.id,
            AIWalletRun.state,
            AIWalletRun.finished_at,
            AIWalletRun.allocation,
            AIWalletRun.quoted_max,
            AIWalletRun.debited,
        )
        .where(AIWalletRun.user_id == bucket.user_id)
        .execution_options(yield_per=256)
    )
    with db.execute(runs) as rows:
        for row in rows:
            reserved = holds.pop(row.id, None)
            if reserved is not None:
                _verify_allocation(row, bucket.id, reserved)
            elif isinstance(row.allocation, list) and any(
                isinstance(entry, dict) and entry.get("bucket_id") == bucket.id
                for entry in row.allocation
            ):
                conflict()
    if holds:  # Missing run or a run owned by someone else.
        conflict()


def _verify_events(db, bucket, units):
    rows = _event_rows(db, bucket)
    if next(rows, None) != ("grant", bucket.user_id, None, units, 0):
        conflict()
    available, reserved = units, 0
    holds = {}
    released = set()
    for kind, actor, run, delta, held in rows:
        if actor != bucket.user_id or not run or type(delta) is not int or type(held) is not int:
            conflict()
        available += delta
        reserved += held
        if min(available, reserved) < 0 or available + reserved != units:
            conflict()
        if kind == "reserve" and held > 0 and run not in holds:
            holds[run] = held
        elif kind == "release" and run not in released and holds.get(run) == delta:
            released.add(run)
        else:
            conflict()
    if holds.keys() != released or (available, reserved) != (bucket.available, bucket.reserved):
        conflict()
    _verify_runs(db, bucket, holds)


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
