"""P05。调用时已持有用户写锁，锁定原订单批次，按原始授予和流水核对可冲正额度。"""

from sqlalchemy import case, func, select

from app.errors import ApiError
from app.models.ai import AIWalletBucket, AIWalletEvent, AIWalletRun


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
    # 全局相抵不证明本人的每一笔预占都已释放。拒绝跨账号、无原请求或错配的退回。
    activity = (
        (event.actor_id == order.user_id)
        & (AIWalletRun.user_id == order.user_id)
        & (event.available_delta + event.reserved_delta == 0)
        & (
            ((event.kind == "reserve") & (event.reserved_delta > 0))
            | ((event.kind == "release") & (event.reserved_delta < 0))
        )
    )
    invalid = db.execute(
        select(event.run_id)
        .outerjoin(AIWalletRun, AIWalletRun.id == event.run_id)
        .where(event.bucket_id == bucket.id, event.kind.in_(("reserve", "release")))
        .group_by(event.run_id)
        .having(
            (func.count() != 2)
            | (func.sum(case((activity, 1), else_=0)) != 2)
            | (func.sum(event.reserved_delta) != 0)
        )
        .limit(1)
    ).first()
    if invalid is not None:
        raise error
    return bucket
