"""折扣券报价、锁定、释放与核销。

优惠券在创建订单时锁定，支付/人工确认履约后核销；订单取消或超时释放。
所有状态迁移都以数据库条件更新完成，避免并发重复使用同一张券。
"""

from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models.marketing import MarketingCoupon
from app.time import utcnow

ONLINE_LOCK_MINUTES = 30
MANUAL_LOCK_MINUTES = 60 * 24 * 7


def check_order_replay(order, sku, coupon_code):
    """同一幂等键只能取回同商品、同券的原报价，不重新锁券。"""
    if order.product_snapshot.get("sku") != sku:
        raise ApiError(409, 40901, "幂等键已用于另一件商品")
    if (order.coupon_code or "").strip().upper() != (coupon_code or "").strip().upper():
        raise ApiError(409, 40901, "幂等键已用于不同的折扣券选择")


def discount_terms(value):
    """列表、活动配置和结算共用同一组规则，不推算旧券的缺失比例。"""
    if not isinstance(value, dict):
        raise ValueError("折扣券配置无效")
    try:
        percent = int(value.get("percent_off") or 0)
        minimum = int(value.get("min_amount_cents") or 0)
        maximum = int(value.get("max_discount_cents") or 0)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("折扣券配置无效") from exc
    if not 1 <= percent <= 90:
        raise ValueError("折扣券减免比例必须在 1%-90% 之间")
    if minimum < 0 or maximum < 0:
        raise ValueError("折扣券金额配置无效")
    return percent, minimum, maximum


def display_status(row):
    """仅映射对外状态，保留原券和历史订单的账务记录。"""
    if row.kind == "discount" and row.status == "active":
        try:
            discount_terms(row.value)
        except ValueError:
            return "invalid"
    return row.status


def release_expired(db: Session, now=None):
    """把超过锁定时限的券原子释放为 active，返回释放数量。"""
    at = now or utcnow()
    result = db.execute(
        update(MarketingCoupon)
        .where(
            MarketingCoupon.status == "locked",
            MarketingCoupon.locked_until.is_not(None),
            MarketingCoupon.locked_until <= at,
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
    try:
        percent, minimum, maximum = discount_terms(row.value)
    except ValueError as exc:
        raise ApiError(409, 40908, "折扣券配置无效，暂不可用，请联系客服") from exc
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
    release_expired(db)
    now = utcnow()
    until = now + timedelta(minutes=minutes)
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


def require_order_lock(db: Session, order, *, consume=False):
    """锁超时或已转给其他订单时保留收款证据，拒绝按旧折扣履约。"""
    if not order.coupon_id and not order.coupon_code and not order.discount_cents:
        return
    now = utcnow()
    conditions = (
        MarketingCoupon.id == order.coupon_id,
        MarketingCoupon.code == order.coupon_code,
        MarketingCoupon.user_id == order.user_id,
        MarketingCoupon.kind == "discount",
        MarketingCoupon.status == "locked",
        MarketingCoupon.locked_ref == order.order_no,
        MarketingCoupon.locked_until > now,
    )
    if consume:
        result = db.execute(
            update(MarketingCoupon)
            .where(*conditions)
            .values(status="used", used_at=now, locked_at=None, locked_until=None, locked_ref=None)
            .execution_options(synchronize_session=False)
        )
        valid = result.rowcount == 1
    else:
        valid = (
            db.scalar(select(MarketingCoupon.id).where(*conditions).with_for_update()) is not None
        )
    if not valid:
        raise ApiError(409, 40909, "订单折扣券锁定已失效，请先核对订单与收款记录")
