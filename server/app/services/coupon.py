"""折扣券报价、锁定、释放与核销。

优惠券创建订单时锁定；未确认订单取消或超时释放。人工确认收款后继续保留，履约才核销。
所有状态迁移都以数据库条件更新完成，避免并发重复使用同一张券。
"""

from datetime import timedelta

from sqlalchemy import exists, select, update
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models.marketing import MarketingCoupon
from ..models.operations import CommerceManualLedger, CommerceManualOrder
from ..time import utcnow

ONLINE_LOCK_MINUTES = 30
MANUAL_LOCK_MINUTES = 60 * 24 * 7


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


def _committed_manual():
    # A confirmed payment reserves the discount until fulfillment. Older
    # confirmed orders with incomplete attribution must not be auto-reassigned.
    return exists().where(
        CommerceManualOrder.coupon_id == MarketingCoupon.id,
        CommerceManualOrder.status.in_(("confirmed", "fulfilled", "refunding", "refunded")),
    )


def release_expired(db: Session, now=None):
    """把超过锁定时限的券原子释放为 active，返回释放数量。"""
    at = now or utcnow()
    due = (
        MarketingCoupon.status == "locked",
        MarketingCoupon.locked_until.is_not(None),
        MarketingCoupon.locked_until <= at,
    )
    # Skip a concurrent confirmation while it holds the coupon. Recheck the
    # order transition in a fresh PostgreSQL statement after obtaining the lock.
    if db.get_bind().dialect.name == "postgresql":
        # Only sweep rows actually acquired, never an in-flight confirmation.
        ids = db.scalars(
            select(MarketingCoupon.id)
            .where(*due, ~_committed_manual())
            .order_by(MarketingCoupon.id)
            .with_for_update(skip_locked=True)
        ).all()
        if not ids:
            return 0
        due += (MarketingCoupon.id.in_(ids),)
    result = db.execute(
        update(MarketingCoupon)
        .where(*due, ~_committed_manual())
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
            MarketingCoupon.used_at.is_(None),
            (MarketingCoupon.expires_at.is_(None) | (MarketingCoupon.expires_at > now)),
            ~_committed_manual(),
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
    """履约时把锁定券核销；没有锁定券时静默。"""
    now = utcnow()
    db.execute(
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


def revoke_uncommitted(db, coupon_id):
    # The same lock protects a concurrent confirm or fulfillment.
    row = db.scalar(
        select(MarketingCoupon)
        .where(MarketingCoupon.id == coupon_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not row:
        raise ApiError(404, 40401, "优惠券不存在")
    changed = db.execute(
        update(MarketingCoupon)
        .where(
            MarketingCoupon.id == coupon_id,
            MarketingCoupon.status != "used",
            ~_committed_manual(),
        )
        .values(status="revoked")
        .execution_options(synchronize_session=False)
    )
    if changed.rowcount != 1:
        raise ApiError(409, 40901, "已确认收款或已核销的优惠券不能撤销")
    db.refresh(row)
    return row


def discounted(order):
    return bool(order.coupon_id or order.coupon_code or order.discount_cents)


def _matches(order, row, now):
    # Honor the original lock window, not the date the app happens to open
    # the coupon list. A confirmed order may be fulfilled after that window.
    instant = order.confirmed_at if order.status == "confirmed" else now
    return (
        row is not None
        and row.status == "locked"
        and row.used_at is None
        and row.kind == "discount"
        and row.locked_ref == order.order_no
        and row.code == order.coupon_code
        and row.user_id == order.user_id
        and row.locked_at is not None
        and row.locked_until is not None
        and instant is not None
        and row.locked_at <= instant < row.locked_until
        and instant <= now
        and (not row.expires_at or row.locked_at < row.expires_at)
        and (order.status == "confirmed" or order.confirmed_at is None)
        and order.amount_cents > 0
        and order.discount_cents > 0
        and order.amount_cents + order.discount_cents == order.product_snapshot.get("price_cents")
    )


DISCOUNT_REVIEW = "优惠报价已到期或归属待核，请勿转账或重复付款。已付款请保留凭证并联系客服核对原单；尚未付款请重新确认报价。"


def manual_quotes(db, orders, *, lock=False):
    """Batch display, or serialize one order against its actual coupon for a transition."""
    pending = [
        o for o in orders
        if o.status in ("awaiting_contact", "awaiting_payment", "awaiting_review", "confirmed")
        and discounted(o)
    ]
    if not pending:
        return utcnow(), {}
    ids = {o.coupon_id for o in pending if o.coupon_id}
    query = select(MarketingCoupon).where(MarketingCoupon.id.in_(ids))
    if lock:
        query = query.with_for_update()
    rows = {r.id: r for r in db.scalars(query.execution_options(populate_existing=True))}
    commitments = db.execute(
        select(CommerceManualOrder.coupon_id, CommerceManualOrder.id).where(
            CommerceManualOrder.coupon_id.in_(ids),
            CommerceManualOrder.status.in_(("confirmed", "fulfilled", "refunding", "refunded")),
        )
    ).all()
    owners = {}
    for coupon_id, order_id in commitments:
        owners.setdefault(coupon_id, set()).add(order_id)
    posted = set(
        db.scalars(
            select(CommerceManualLedger.order_id).where(
                CommerceManualLedger.order_id.in_([o.id for o in pending])
            )
        )
    )
    now = utcnow()
    results = {}
    for order in pending:
        row = rows.get(order.coupon_id)
        if (
            order.id in posted
            or owners.get(order.coupon_id, set()) - {order.id}
            or not _matches(order, row, now)
        ):
            message = (
                "已确认收款，优惠归属待核。请勿重复付款，联系客服核对原单。"
                if order.status == "confirmed" else DISCOUNT_REVIEW
            )
            results[order.id] = {"discount_review": message}
        elif order.status != "confirmed":
            results[order.id] = {"discount_locked_until": row.locked_until.isoformat() + "Z"}
    return now, results


def consume_manual(db, order):
    # Called after checking the original grant and ledger under the order
    # and coupon locks. The caller rolls back the entire fulfillment on error.
    if not discounted(order):
        return
    changed = db.execute(
        update(MarketingCoupon)
        .where(
            MarketingCoupon.id == order.coupon_id,
            MarketingCoupon.user_id == order.user_id,
            MarketingCoupon.code == order.coupon_code,
            MarketingCoupon.status == "locked",
            MarketingCoupon.locked_ref == order.order_no,
            MarketingCoupon.used_at.is_(None),
            MarketingCoupon.locked_at <= order.confirmed_at,
            MarketingCoupon.locked_until > order.confirmed_at,
        )
        .values(status="used", used_at=utcnow(), locked_at=None, locked_until=None, locked_ref=None)
        .execution_options(synchronize_session=False)
    )
    if changed.rowcount != 1:
        raise ApiError(409, 40977, DISCOUNT_REVIEW, data={"discount_review": DISCOUNT_REVIEW})
