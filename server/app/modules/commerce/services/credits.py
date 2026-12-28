"""P05。调用时已持有用户写锁，锁定原订单批次，按原始授予和流水核对可冲正额度。"""

from sqlalchemy import select

from app.errors import ApiError
from app.models.ai import AIWalletBucket, AIWalletEvent
from app.modules.ai.services import ai_wallet


def refundable(db, order, source, units):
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
    if (
        not bucket
        or units <= 0
        or bucket.scope != "general"
        or bucket.available != units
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
