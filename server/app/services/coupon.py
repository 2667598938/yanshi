"""折扣券报价、锁定、释放与核销。

优惠券在创建订单时锁定，支付/人工确认履约后核销；在线订单锁超时释放，
人工订单没有过期时间，券一直占用到履约核销或订单取消/驳回/关闭释放，
避免锁过期后同一张券在第二单再用、第一单仍按折扣履约（一券两用）。
所有状态迁移都以数据库条件更新完成，避免并发重复使用同一张券。
"""

from datetime import timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models.marketing import MarketingCoupon
from ..models.operations import CommerceManualOrder
from ..time import utcnow

ONLINE_LOCK_MINUTES = 30
# 人工订单锁券不设期限（locked_until=None）：占用到履约/取消为止。
MANUAL_LOCK_MINUTES = None
# 人工订单进入这些终态后锁券才可释放；其余状态（含已履约的异常残留锁）
# 都不得因锁过期被自动释放，防止存量 7 天锁到期后一券两用。
_MANUAL_RELEASED_STATUSES = ("cancelled", "rejected", "closed")


def _coupon_value(row):
    value = dict(row.value or {})
    try:
        percent = int(value.get("percent_off") or 0)
        minimum = int(value.get("min_amount_cents") or 0)
        maximum = int(value.get("max_discount_cents") or 0)
    except (TypeError, ValueError) as exc:
        raise ApiError(500, 50001, "折扣券配置无效") from exc
    if percent <= 0 or percent > 90:
        raise ApiError(500, 50001, "折扣券减免比例必须在 1%-90% 之间")
    if minimum < 0 or maximum < 0:
        raise ApiError(500, 50001, "折扣券金额配置无效")
    return percent, minimum, maximum


def release_expired(db: Session, now=None):
    """把超过锁定时限的券原子释放为 active，返回释放数量。

    锁在未终结人工订单上的券不释放：人工订单本身不过期，释放后券会被
    第二单占用，而第一单仍按折扣价履约。存量带 7 天期限的人工锁同样受
    此保护，直到订单履约核销或取消/驳回/关闭时显式释放。
    """
    at = now or utcnow()
    held_by_manual_order = select(CommerceManualOrder.order_no).where(
        CommerceManualOrder.status.notin_(_MANUAL_RELEASED_STATUSES)
    )
    result = db.execute(
        update(MarketingCoupon)
        .where(
            MarketingCoupon.status == "locked",
            MarketingCoupon.locked_until.is_not(None),
            MarketingCoupon.locked_until <= at,
            or_(
                MarketingCoupon.locked_ref.is_(None),
                MarketingCoupon.locked_ref.notin_(held_by_manual_order),
            ),
        )
        .values(status="active", locked_at=None, locked_until=None, locked_ref=None)
        .execution_options(synchronize_session=False)
    )
    return int(result.rowcount or 0)


def quote(db: Session, user, code, amount_cents):
    """校验归属/状态/有效期并算出抵扣分；不修改目标券状态。"""
    release_expired(db)
    code = (code or "").strip().upper()
    if not code:
        return None, 0
    row = (
        db.query(MarketingCoupon)
        .filter(
            MarketingCoupon.user_id == user.id,
            MarketingCoupon.code == code,
        )
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, 40401, "优惠券不存在或不属于当前账号")
    if row.kind != "discount":
        raise ApiError(409, 40903, "该优惠券不是折扣券，请在活动中心兑换")
    if row.status != "active":
        raise ApiError(409, 40904, "优惠券已被使用、锁定或已失效")
    if row.expires_at and row.expires_at <= utcnow():
        raise ApiError(409, 40905, "优惠券已过期")
    percent, minimum, maximum = _coupon_value(row)
    if amount_cents < minimum:
        raise ApiError(409, 40906, "订单金额未达到该优惠券的使用门槛")
    discount = amount_cents * percent // 100
    if maximum:
        discount = min(discount, maximum)
    discount = max(0, min(discount, amount_cents))
    if discount <= 0:
        raise ApiError(409, 40907, "该订单没有可抵扣金额")
    return row, discount


def lock(db: Session, coupon: MarketingCoupon, order_no: str, minutes: int | None):
    """把 active 券原子地锁到订单；并发失败返回 409。

    minutes=None 表示无期限占用（人工订单），只能由履约核销或订单
    取消/驳回/关闭显式释放，不会被 release_expired 自动释放。
    """
    release_expired(db)
    now = utcnow()
    until = now + timedelta(minutes=minutes) if minutes is not None else None
    result = db.execute(
        update(MarketingCoupon)
        .where(
            MarketingCoupon.id == coupon.id,
            MarketingCoupon.status == "active",
        )
        .values(
            status="locked",
            locked_at=now,
            locked_until=until,
            locked_ref=order_no,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise ApiError(409, 40904, "优惠券已被其他订单占用，请更换优惠券")
    db.flush()


def release(db: Session, order_no: str):
    """订单取消/关闭时释放该订单锁定的券。"""
    db.execute(
        update(MarketingCoupon)
        .where(
            MarketingCoupon.status == "locked",
            MarketingCoupon.locked_ref == order_no,
        )
        .values(status="active", locked_at=None, locked_until=None, locked_ref=None)
        .execution_options(synchronize_session=False)
    )


def consume(db: Session, order_no: str):
    """履约时把锁定券核销，返回核销行数；没有锁定券时为 0。

    调用方若订单带券（coupon_id 非空）必须检查返回值：为 0 说明券已
    被释放/占用/核销到别处，继续按折扣履约即一券两用，应拒绝履约。
    """
    now = utcnow()
    result = db.execute(
        update(MarketingCoupon)
        .where(
            MarketingCoupon.status == "locked",
            MarketingCoupon.locked_ref == order_no,
        )
        .values(
            status="used",
            used_at=now,
            locked_at=None,
            locked_until=None,
            locked_ref=None,
        )
        .execution_options(synchronize_session=False)
    )
    return int(result.rowcount or 0)
