"""Validate the original manual credit before recording an unused Token reversal."""

import re
from datetime import timedelta
from time import monotonic

from sqlalchemy import case, cast, func, select
from sqlalchemy.dialects.postgresql import JSONB

from ..errors import ApiError
from ..models import Audit, CommerceOrder
from ..models.ai import AIWalletBucket, AIWalletEvent, AIWalletRun
from ..models.operations import CommerceManualLedger, GiftReceipt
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
            event.created_at,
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


# Restored allocations have no bucket FK or reverse index. Bound the input
# of each check (not just the number of hits) and time spent under buyer lock.
_RUN_PAGE_SIZE = 2048
_RUN_CHECK_SECONDS = 1.0


def _references_bucket(db, allocation, bucket_id):
    # A restored ID encoded as a decimal string is conflicting evidence too.
    if db.get_bind().dialect.name == "postgresql":
        entries = cast(allocation, JSONB)
        return entries.contains([{"bucket_id": bucket_id}]) | entries.contains(
            [{"bucket_id": str(bucket_id)}]
        )
    entries = func.json_each(allocation).table_valued("type", "value")
    source = case((entries.c.type == "object", func.json_extract(entries.c.value, "$.bucket_id")))
    return select(1).select_from(entries).where(source.in_([bucket_id, str(bucket_id)])).exists()


def _verify_other_owners(db, bucket):
    run = AIWalletRun
    deadline = monotonic() + _RUN_CHECK_SECONDS
    cursor = None
    while True:
        query = select(run.id, run.user_id, run.allocation).order_by(run.id).limit(_RUN_PAGE_SIZE)
        if cursor is not None:
            query = query.where(run.id > cursor)
        page = query.subquery()

        # Keep other owners' allocations in the database. Check every position,
        # including split debits with no surviving events for this bucket.
        refers = _references_bucket(db, page.c.allocation, bucket.id)
        count, cursor, conflicts = db.execute(
            select(
                func.count(),
                func.max(page.c.id),
                func.count().filter(page.c.user_id != bucket.user_id, refers),
            ).select_from(page)
        ).one()
        if conflicts or monotonic() >= deadline:
            conflict()
        if count < _RUN_PAGE_SIZE:
            return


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
                isinstance(entry, dict) and entry.get("bucket_id") in (bucket.id, str(bucket.id))
                for entry in row.allocation
            ):
                conflict()
    if holds:  # Missing run or a run owned by someone else.
        conflict()


def _verify_events(db, bucket, units, confirmed_at, now):
    rows = _event_rows(db, bucket)
    grant = next(rows, None)
    if (
        grant is None
        or grant[:5] != ("grant", bucket.user_id, None, units, 0)
        or not confirmed_at <= grant[5] <= now
    ):
        conflict()
    available, reserved = units, 0
    holds = {}
    released = set()
    for kind, actor, run, delta, held, created_at in rows:
        if not grant[5] <= created_at <= now:
            conflict()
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
    _verify_other_owners(db, bucket)


def _verify_expiry(order, bucket):
    # Mirror grant_order_tokens. Only an explicit null authorizes a perpetual
    # purchase. A legacy duration must date the grant to this fulfillment.
    days = order.product_snapshot.get("token_valid_days", 365)
    if days is None:
        if bucket.expires_at is not None:
            conflict()
        return
    if type(days) is not int or not 1 <= days <= 3650 or bucket.expires_at is None:
        conflict()
    duration = timedelta(days=days)
    if (
        not bucket.expires_at - order.fulfilled_at
        <= duration
        <= bucket.expires_at - order.confirmed_at
    ):
        conflict()


def unused_bucket(db, order):
    """Caller holds the order and buyer locks through the transition and audit."""
    # The manual grant key must fit "manual:" plus the entire MO number.
    # A restored bucket can agree with a damaged order, even across sources.
    if (
        not re.fullmatch(r"MO\S{1,23}", order.order_no or "")
        or db.scalar(select(CommerceOrder.id).where(CommerceOrder.order_no == order.order_no))
        is not None
    ):
        conflict()

    now = utcnow()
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
        or not order.created_at <= order.confirmed_at <= order.fulfilled_at <= now
        or order.cancelled_at is not None
    ):
        conflict()

    ledger = CommerceManualLedger
    postings = db.execute(
        select(
            ledger.account, ledger.direction, ledger.amount_cents, ledger.units, ledger.created_at
        )
        .where(ledger.order_id == order.id)
        .order_by(ledger.account)
        .limit(3)
        .with_for_update()
    ).all()
    if [row[:4] for row in postings] != [
        ("cash", "credit", order.amount_cents, 0),
        ("token", "credit", order.amount_cents, units),
    ]:
        conflict()
    if any(not order.confirmed_at <= row.created_at <= now for row in postings):
        conflict()
    # Either surviving gift record contradicts a paid manual order.
    if (
        db.scalar(select(GiftReceipt.request_id).where(GiftReceipt.order_no == order.order_no))
        is not None
    ):
        conflict()
    # A cancelled, rejected or closed order cannot also be a fulfilled sale.
    if (
        db.scalar(
            select(Audit.id)
            .where(
                Audit.action.in_(
                    (
                        "commerce.manual.cancel",
                        "admin.commerce.manual.reject",
                        "admin.commerce.manual.close",
                        "admin.commerce.manual.refund",
                        "admin.commerce.manual.unfulfilled_refund",
                        "admin.commerce.manual.gift",
                    )
                ),
                Audit.detail == order.order_no,
            )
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
    _verify_expiry(order, bucket)
    _verify_events(db, bucket, units, order.confirmed_at, now)
    return bucket
