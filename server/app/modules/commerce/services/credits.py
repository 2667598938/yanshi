"""P05。调用时已持有用户写锁，锁定原订单批次，按原始授予和流水核对可冲正额度。"""

from sqlalchemy import case, func, select

from app.errors import ApiError
from app.models.ai import AIWalletBucket, AIWalletEvent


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

    event = AIWalletEvent
    grant = event.kind == "grant"
    original = (
        grant
        & (event.available_delta == units)
        & (event.reserved_delta == 0)
        & (event.actor_id == order.user_id)
        & event.run_id.is_(None)
    )
    totals = db.execute(
        select(
            func.sum(event.available_delta),
            func.sum(event.reserved_delta),
            func.sum(case((grant, 1), else_=0)),
            func.sum(case((original, 1), else_=0)),
            func.sum(case((event.kind.not_in(("grant", "reserve", "release")), 1), else_=0)),
        ).where(event.bucket_id == bucket.id)
    ).one()
    if tuple(totals) != (units, 0, 1, 1, 0):
        raise error
    return bucket
