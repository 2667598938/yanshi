"""折扣券报价、锁定、释放与核销。

优惠券在创建订单时锁定，支付/人工确认履约后核销；订单取消或超时释放。
所有状态迁移都以数据库条件更新完成，避免并发重复使用同一张券。
"""

from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models.commerce import CommerceOrder
from ..models.marketing import MarketingCoupon
from ..models.operations import CommerceManualOrder
from ..time import utcnow

ONLINE_LOCK_MINUTES = 30
MANUAL_LOCK_MINUTES = 60 * 24 * 7


INVALID_DISCOUNT_REASON = "折扣券配置不完整或无效"
INVALID_DISCOUNT_MESSAGE = INVALID_DISCOUNT_REASON + "，请联系管理员处理"


def _integer_field(value, key, default=None):
    raw = value.get(key, default)
    if default is not None and (raw is None or raw == ""):
        raw = default
    # Never infer a missing or fractional discount, or treat a boolean as money.
    if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
        raise ValueError(key)
    parsed = int(raw)
    if isinstance(raw, float) and raw != parsed:
        raise ValueError(key)
    return parsed


def discount_terms(value):
    """Parse explicit integer discount terms without guessing legacy values."""
    if not isinstance(value, dict):
        raise ValueError("discount configuration")
    percent = _integer_field(value, "percent_off")
    minimum = _integer_field(value, "min_amount_cents", 0)
    maximum = _integer_field(value, "max_discount_cents", 0)
    if not 1 <= percent <= 90 or minimum < 0 or maximum < 0:
        raise ValueError("discount configuration")
    return percent, minimum, maximum


def invalid_discount(value):
    try:
        discount_terms(value)
    except (ValueError, TypeError, OverflowError):
        return True
    return False


def unavailable_reason(row):
    """Expose a derived availability state, leaving persisted lifecycle intact."""
    if row.kind == "discount" and row.status == "active" and invalid_discount(row.value):
        return INVALID_DISCOUNT_MESSAGE
    return ""


def require_discount_terms(row):
    """Apply the same legacy rejection to checkout and direct redemption."""
    try:
        return discount_terms(row.value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ApiError(409, 40908, INVALID_DISCOUNT_MESSAGE) from exc


def _releasable(now):
    # 旧版已发起的支付和待审核凭证可能还带有限时锁，不能释放给第二单。
    online = (
        select(CommerceOrder.id)
        .where(
            CommerceOrder.order_no == MarketingCoupon.locked_ref,
            CommerceOrder.coupon_id == MarketingCoupon.id,
            CommerceOrder.payment_status.in_(["processing", "paid"]),
        )
        .exists()
    )
    manual = (
        select(CommerceManualOrder.id)
        .where(
            CommerceManualOrder.order_no == MarketingCoupon.locked_ref,
            CommerceManualOrder.coupon_id == MarketingCoupon.id,
            CommerceManualOrder.status.in_(["awaiting_review", "confirmed"]),
        )
        .exists()
    )
    return (
        (MarketingCoupon.status == "locked")
        & (MarketingCoupon.locked_until <= now)
        & ~online
        & ~manual
    )


def reservation_valid(db, order):
    if not order.coupon_id:
        return not order.discount_cents
    return (
        db.scalar(
            select(MarketingCoupon.id).where(
                MarketingCoupon.id == order.coupon_id,
                MarketingCoupon.user_id == order.user_id,
                MarketingCoupon.locked_ref == order.order_no,
                MarketingCoupon.status == "locked",
                ~_releasable(utcnow()) | MarketingCoupon.locked_until.is_(None),
            )
        )
        is not None
    )


def retain(db, order):
    """进入渠道支付、凭证审核或确认收款时，原订单独占到明确结论。"""
    if not order.coupon_id and not order.discount_cents:
        return
    result = db.execute(
        update(MarketingCoupon)
        .where(
            MarketingCoupon.id == order.coupon_id,
            MarketingCoupon.user_id == order.user_id,
            MarketingCoupon.locked_ref == order.order_no,
            MarketingCoupon.status == "locked",
            ~_releasable(utcnow()) | MarketingCoupon.locked_until.is_(None),
        )
        .values(locked_until=None)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise ApiError(409, 40904, "原订单优惠已失效。未付款请取消后重选，已付款请联系客服")


def release_expired(db: Session, now=None):
    """把超过锁定时限的券原子释放为 active，返回释放数量。"""
    at = now or utcnow()
    result = db.execute(
        update(MarketingCoupon)
        .where(_releasable(at))
        .values(status="active", locked_at=None, locked_until=None, locked_ref=None)
        .execution_options(synchronize_session=False)
    )
    return int(result.rowcount or 0)


def quote(db: Session, user, code, amount_cents):
    """校验归属/状态/有效期并算出抵扣分；不修改目标券状态。"""
    now = utcnow()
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
    released = row.status == "locked" and db.scalar(
        select(MarketingCoupon.id).where(MarketingCoupon.id == row.id, _releasable(now))
    )
    if row.status != "active" and not released:
        raise ApiError(409, 40904, "优惠券已被使用、锁定或已失效")
    if row.expires_at and row.expires_at <= now:
        raise ApiError(409, 40905, "优惠券已过期")
    percent, minimum, maximum = require_discount_terms(row)
    if amount_cents < minimum:
        raise ApiError(409, 40906, "订单金额未达到该优惠券的使用门槛")
    discount = amount_cents * percent // 100
    if maximum:
        discount = min(discount, maximum)
    discount = max(0, min(discount, amount_cents))
    if discount <= 0:
        raise ApiError(409, 40907, "该订单没有可抵扣金额")
    return row, discount


def lock(db: Session, coupon: MarketingCoupon, order_no: str, minutes: int):
    """把 active 券原子地锁到订单；并发失败返回 409。"""
    now = utcnow()
    until = now + timedelta(minutes=minutes)
    result = db.execute(
        update(MarketingCoupon)
        .where(
            MarketingCoupon.id == coupon.id,
            (MarketingCoupon.expires_at.is_(None) | (MarketingCoupon.expires_at > now)),
            (MarketingCoupon.status == "active") | _releasable(now),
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


def consume(db: Session, order):
    """折扣订单须在发放权益的同一事务核销本单的券。"""
    if not order.coupon_id and not order.discount_cents:
        return
    now = utcnow()
    result = db.execute(
        update(MarketingCoupon)
        .where(
            MarketingCoupon.status == "locked",
            MarketingCoupon.locked_ref == order.order_no,
            MarketingCoupon.user_id == order.user_id,
            MarketingCoupon.id == order.coupon_id,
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
    if result.rowcount != 1:
        raise ApiError(409, 40904, "订单用券记录不一致，请联系人工核对")
