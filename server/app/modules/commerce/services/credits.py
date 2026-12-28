"""P05。调用时已持有用户写锁，锁定原订单批次，按原始授予和流水核对可冲正额度。"""

from collections import Counter
from datetime import timedelta

from sqlalchemy import select

from app.errors import ApiError
from app.models.ai import AIWalletBucket, AIWalletEvent
from app.modules.ai.services import ai_wallet
from app.time import utcnow


def refundable(db, order, source, units, *, refund=None, prior=()):
    error = ApiError(409, 40901, "原订单额度已使用、存在预占或流水不一致，需人工核对")
    bucket = db.scalar(
        select(AIWalletBucket)
        .where(
            AIWalletBucket.user_id == order.user_id,
            AIWalletBucket.grant_key == f"{source}:{order.order_no}"[:80],
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    held = (
        source == "commerce"
        and refund is not None
        and refund.order_id == order.id
        and refund.user_id == order.user_id
        and refund.status == "processing"
        and refund.held_units == units
    )
    if (
        not bucket
        or units <= 0
        or bucket.scope != "general"
        or (not held and not bucket.valid_at(utcnow()))
        or bucket.available != units - sum(prior)
        or bucket.reserved
    ):
        raise error

    # 自动冲正要求原发放归属和数量完全一致，期间只允许未消费的预占、释放。
    event = AIWalletEvent
    original = (
        (event.kind == "grant")
        & (event.available_delta == units)
        & (event.reserved_delta == 0)
        & (event.actor_id == order.user_id)
        & event.run_id.is_(None)
    )
    if prior:
        # Only the exact debits already matched to sandbox receipts and ledger rows.
        amounts = db.scalars(
            select(event.available_delta).where(
                event.bucket_id == bucket.id, event.kind == "refund"
            )
        )
        if Counter(-n for n in amounts) != Counter(prior):
            raise error
        original |= (
            (event.kind == "refund")
            & (event.actor_id == order.user_id)
            & (event.reserved_delta == 0)
            & event.run_id.is_(None)
        )
    if (
        db.scalar(
            select(event.id)
            .where(
                event.bucket_id == bucket.id, ~original, event.kind.not_in(("reserve", "release"))
            )
            .limit(1)
        )
        is not None
    ):
        raise error

    # 复用逐运行分配核对，涵盖整笔缺失及成对错额，不能只按流水求净额。
    # 同一用户的其他桶有差异时，不阻止本单核实无误的权益冲正。
    rows = ai_wallet.reconcile_buckets(db, order.user_id, bucket.id - 1, 1)["items"]
    if not rows or rows[0]["bucket_id"] != bucket.id or not rows[0]["consistent"]:
        raise error
    return bucket


def grant_order(db, order, now, *, manual=False):
    snapshot = order.product_snapshot
    units = snapshot.get("token_units")
    days = snapshot.get("token_valid_days", 365)
    # Only a purchased snapshot with an explicit null is open-ended.
    gift = manual and order.source != "manual"
    if (
        type(units) is not int
        or units <= 0
        or (gift and days is None)
        or (days is not None and (type(days) is not int or days <= 0))
    ):
        raise ApiError(409, 40901, "额度或有效期限异常，请人工核对")
    key = ("manual:" if manual else "commerce:") + order.order_no
    if (
        db.scalar(
            select(AIWalletBucket.id).where(
                AIWalletBucket.user_id == order.user_id, AIWalletBucket.grant_key == key
            )
        )
        is not None
    ):
        raise ApiError(409, 40901, "订单额度标识已占用，需人工核对")
    bucket = AIWalletBucket(
        user_id=order.user_id,
        grant_key=key,
        scope="general",
        available=units,
        reserved=0,
        expires_at=now + timedelta(days=days) if days is not None else None,
    )
    db.add(bucket)
    db.flush()
    db.add(
        AIWalletEvent(
            bucket_id=bucket.id,
            actor_id=order.user_id,
            kind="grant",
            available_delta=units,
            reserved_delta=0,
        )
    )
