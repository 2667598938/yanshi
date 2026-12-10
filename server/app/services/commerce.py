"""会员/Token 商品、订单、支付回调、履约、退款与财务流水。

边界：
- 真实微信/支付宝适配器需要商户凭证；未配置时明确 503，不伪造支付成功。
- sandbox 只在非 production 且 Owner 显式把 payment_mode 设为 sandbox 时可用。
- 支付成功以经过校验的回调/主动查单为事实源；订单只履约一次。
"""

import json
import secrets
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from ..database import begin_write_transaction
from ..errors import ApiError
from ..models import (
    CommerceLedger,
    CommerceOrder,
    CommercePayment,
    CommercePaymentEvent,
    CommerceProduct,
    CommerceRefund,
    Config,
    User,
)
from ..models.ai import AIWalletBucket, AIWalletEvent
from ..models.operations import CommerceManualLedger, CommerceManualOrder
from ..time import utcnow
from . import coupon, payment_adapters
from .billing import VIP_PLANS_DEFAULT

MODES = {"disabled", "manual", "sandbox", "wechat", "alipay"}
REAL_PROVIDERS = {"wechat", "alipay"}


def _write(db):
    # 先加写锁再做状态检查；见 database.begin_write_transaction。
    begin_write_transaction(db)


def _config(db, key, default):
    row = db.get(Config, key)
    if row is None:
        return default
    try:
        return json.loads(row.config_value)
    except (TypeError, ValueError):
        return row.config_value


def payment_mode(db, settings):
    mode = _config(db, "commerce_payment_mode", settings.commerce_payment_mode)
    return mode if mode in MODES else "manual"


def set_payment_mode(db, mode, actor_id):
    if mode not in MODES:
        raise ApiError(400, 40001, "未知支付模式")
    row = db.get(Config, "commerce_payment_mode")
    if row is None:
        db.add(
            Config(
                config_key="commerce_payment_mode",
                config_value=json.dumps(mode),
                updated_by=actor_id,
            )
        )
    else:
        row.config_value = json.dumps(mode)
        row.updated_by = actor_id
        row.updated_at = utcnow()
    db.commit()


def _order_no():
    return "YS" + utcnow().strftime("%Y%m%d") + secrets.token_hex(4).upper()


def _refund_no():
    return "RF" + utcnow().strftime("%Y%m%d") + secrets.token_hex(4).upper()


def seed_products(db, settings):
    """只补缺失的会员 SKU，不覆盖管理员已改价格/上下架。"""
    for key, default in VIP_PLANS_DEFAULT.items():
        sku = f"vip_{key}"
        if db.scalar(select(CommerceProduct.id).where(CommerceProduct.sku == sku)) is not None:
            continue
        price = getattr(settings, f"vip_price_{key}", default["price_cny"])
        db.add(
            CommerceProduct(
                sku=sku,
                kind="membership",
                title=f"研时 VIP {default['label']}",
                description=f"有效期 {default['days']} 天，到期不自动续费。",
                price_cents=int(price) * 100,
                days=default["days"],
                active=1,
                sort_order=list(VIP_PLANS_DEFAULT).index(key),
            )
        )


def product_payload(row):
    return {
        "id": row.id,
        "sku": row.sku,
        "kind": row.kind,
        "title": row.title,
        "description": row.description,
        "price_cents": row.price_cents,
        "price_cny": f"{Decimal(row.price_cents) / 100:.2f}",
        "original_price_cents": row.original_price_cents,
        "original_price_cny": (
            f"{Decimal(row.original_price_cents) / 100:.2f}" if row.original_price_cents else ""
        ),
        "currency": row.currency,
        "level": row.level,
        "badge": row.badge,
        "perks": list(row.perks or []),
        "featured": bool(row.featured),
        "purchase_limit_per_user": row.purchase_limit_per_user,
        "audience": row.audience,
        "days": row.days,
        "token_units": row.token_units,
        "token_valid_days": row.token_valid_days,
        "active": bool(row.active),
        "sort_order": row.sort_order,
        "version": row.version,
    }


def list_products(db, *, include_inactive=False):
    query = select(CommerceProduct).order_by(CommerceProduct.sort_order, CommerceProduct.id)
    if not include_inactive:
        query = query.where(CommerceProduct.active == 1)
    return [product_payload(row) for row in db.scalars(query).all()]


def order_payload(row, *, include_payments=False, db=None):
    data = {
        "order_no": row.order_no,
        "status": row.status,
        "payment_status": row.payment_status,
        "fulfillment_status": row.fulfillment_status,
        "amount_cents": row.amount_cents,
        "amount_cny": f"{Decimal(row.amount_cents) / 100:.2f}",
        "currency": row.currency,
        "product": row.product_snapshot,
        "coupon_code": row.coupon_code,
        "discount_cents": row.discount_cents,
        "original_amount_cents": row.amount_cents + row.discount_cents,
        "refunded_cents": row.refunded_cents,
        "paid_at": row.paid_at.isoformat() if row.paid_at else None,
        "fulfilled_at": row.fulfilled_at.isoformat() if row.fulfilled_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
    if include_payments and db is not None:
        payments = db.scalars(
            select(CommercePayment)
            .where(CommercePayment.order_id == row.id)
            .order_by(CommercePayment.id)
        ).all()
        data["payments"] = [
            {
                "provider": p.provider,
                "provider_trade_no": p.provider_trade_no,
                "status": p.status,
                "amount_cents": p.amount_cents,
                "payment_url": p.payment_url,
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
            for p in payments
        ]
        refunds = db.scalars(
            select(CommerceRefund)
            .where(CommerceRefund.order_id == row.id)
            .order_by(CommerceRefund.id)
        ).all()
        data["refunds"] = [
            {
                "refund_no": r.refund_no,
                "amount_cents": r.amount_cents,
                "status": r.status,
                "reason": r.reason,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in refunds
        ]
    return data


def _get_order(db, order_no):
    row = db.scalar(select(CommerceOrder).where(CommerceOrder.order_no == order_no))
    if row is None:
        raise ApiError(404, 40401, "订单不存在")
    return row


def _assert_provider(db, settings, provider, mode):
    if provider == "sandbox":
        if settings.environment == "production" or mode != "sandbox":
            raise ApiError(403, 40301, "沙箱支付未开放")
        return
    if provider == "wechat":
        configured = all(
            [
                settings.wechat_pay_mch_id,
                settings.wechat_pay_app_id,
                settings.wechat_pay_api_v3_key,
                settings.wechat_pay_cert_serial,
                settings.wechat_pay_private_key,
            ]
        )
    elif provider == "alipay":
        configured = all(
            [settings.alipay_app_id, settings.alipay_private_key, settings.alipay_public_key]
        )
    else:
        raise ApiError(400, 40001, "未知支付渠道")
    if mode != provider or not configured:
        raise ApiError(503, 50301, f"{provider} 支付商户凭证未配置，暂不可用")
    if not settings.commerce_online_enabled:
        raise ApiError(503, 50303, "在线支付总开关未开启，真实扣费保持关闭")


def purchasable(db, settings):
    """在线支付购买入口；manual 模式走独立人工订单，不算在线可支付。"""
    mode = payment_mode(db, settings)
    if mode == "sandbox":
        return settings.environment != "production"
    if mode == "wechat":
        return bool(
            settings.commerce_online_enabled
            and settings.wechat_pay_mch_id
            and settings.wechat_pay_app_id
            and settings.wechat_pay_api_v3_key
            and settings.wechat_pay_cert_serial
            and settings.wechat_pay_private_key
            and settings.wechat_pay_platform_public_key
            and len(settings.wechat_pay_api_v3_key) == 32
        )
    if mode == "alipay":
        return bool(
            settings.commerce_online_enabled
            and settings.alipay_app_id
            and settings.alipay_private_key
            and settings.alipay_public_key
        )
    return False


def manual_purchasable(db, settings):
    return payment_mode(db, settings) == "manual"


def _audience_ok(product, user):
    # 与人工订单（operations._audience_ok）同一语义：注册 7 天内为新用户。
    if product.audience == "new_user":
        return user.created_at is not None and (utcnow() - user.created_at).days <= 7
    if product.audience == "existing_user":
        return user.created_at is not None and (utcnow() - user.created_at).days > 7
    return True


def _purchase_limit_ok(db, product, user):
    if not product.purchase_limit_per_user:
        return True
    # 在线与人工订单合并计数，防跨渠道绕过限购；已关闭/已全额退款不占名额。
    online = db.scalar(
        select(func.count(CommerceOrder.id)).where(
            CommerceOrder.user_id == user.id,
            CommerceOrder.product_id == product.id,
            CommerceOrder.status.notin_(["closed", "refunded"]),
        )
    )
    manual = db.scalar(
        select(func.count(CommerceManualOrder.id)).where(
            CommerceManualOrder.user_id == user.id,
            CommerceManualOrder.product_id == product.id,
            CommerceManualOrder.status.notin_(["cancelled", "rejected", "closed", "refunded"]),
        )
    )
    return int(online or 0) + int(manual or 0) < product.purchase_limit_per_user


def create_order(db, settings, user, sku, idempotency_key, coupon_code=""):
    if not purchasable(db, settings):
        raise ApiError(403, 40301, "购买暂未开放，请使用邀请码或等待管理员开启")
    # 限购/audience 检查与下单须在同一写锁内，防并发突破限购。
    _write(db)
    locked_user = db.scalar(select(User).where(User.id == user.id).with_for_update())
    if locked_user is None:
        raise ApiError(404, 40401, "用户不存在")
    user = locked_user
    existing = db.scalar(
        select(CommerceOrder).where(
            CommerceOrder.user_id == user.id,
            CommerceOrder.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.product_snapshot.get("sku") != sku:
            raise ApiError(409, 40901, "幂等键已用于另一件商品")
        return existing
    product = db.scalar(
        select(CommerceProduct).where(CommerceProduct.sku == sku, CommerceProduct.active == 1)
    )
    if product is None:
        raise ApiError(404, 40401, "商品不存在或已下架")
    if not _audience_ok(product, user):
        raise ApiError(403, 40301, "当前商品不面向该用户开放")
    if not _purchase_limit_ok(db, product, user):
        raise ApiError(409, 40901, "该商品已达到购买次数上限")
    snapshot = product_payload(product)
    discount = 0
    locked_coupon = None
    if coupon_code:
        locked_coupon, discount = coupon.quote(db, user, coupon_code, product.price_cents)
    row = CommerceOrder(
        order_no=_order_no(),
        user_id=user.id,
        product_id=product.id,
        product_snapshot=snapshot,
        amount_cents=product.price_cents - discount,
        currency=product.currency,
        status="pending",
        payment_status="pending",
        fulfillment_status="none",
        idempotency_key=idempotency_key,
        coupon_id=locked_coupon.id if locked_coupon else None,
        coupon_code=locked_coupon.code if locked_coupon else "",
        discount_cents=discount,
    )
    db.add(row)
    if locked_coupon is not None:
        coupon.lock(db, locked_coupon, row.order_no, coupon.ONLINE_LOCK_MINUTES)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(CommerceOrder).where(
                CommerceOrder.user_id == user.id,
                CommerceOrder.idempotency_key == idempotency_key,
            )
        )
        if existing is None:
            raise ApiError(409, 40901, "订单创建冲突，请重试") from None
        return existing
    db.refresh(row)
    return row


def start_payment(db, settings, user, order_no, provider):
    mode = payment_mode(db, settings)
    _assert_provider(db, settings, provider, mode)
    _write(db)
    order = _get_order(db, order_no)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "订单不存在")
    if order.status in {"closed", "refunded"} or order.payment_status == "paid":
        raise ApiError(409, 40901, "订单当前状态不可支付")
    if provider in REAL_PROVIDERS and order.amount_cents <= 0:
        raise ApiError(400, 40001, "零元订单不能发起在线支付，请使用免费权益或人工开通")
    trade_no = "SBX" + secrets.token_hex(12).upper()
    payment_url = f"/orders/{order.order_no}?sandbox=1"
    mode_payload = {"mode": "sandbox", "order_no": order.order_no}
    if provider in REAL_PROVIDERS:
        try:
            adapter = payment_adapters.adapter_for(settings, provider)
            title = (order.product_snapshot or {}).get("title", "研时会员")
            intent = (
                adapter.create_native(order.order_no, order.amount_cents, title)
                if provider == "wechat"
                else adapter.create_page(order.order_no, order.amount_cents, title)
            )
        except payment_adapters.PaymentError as exc:
            raise ApiError(503, 50302, str(exc)) from exc
        trade_no = intent.trade_no
        payment_url = intent.payment_url
        mode_payload = {"mode": "online", "order_no": order.order_no, "provider": provider}
    payment = CommercePayment(
        order_id=order.id,
        provider=provider,
        provider_trade_no=trade_no,
        amount_cents=order.amount_cents,
        currency=order.currency,
        status="pending",
        payment_url=payment_url,
        request_payload=mode_payload,
    )
    order.payment_status = "processing"
    db.add(payment)
    db.commit()
    return payment


def _grant_token(db, user_id, order, snapshot):
    units = int(snapshot.get("token_units") or 0)
    if units <= 0:
        raise ApiError(500, 50001, "Token 商品配置错误")
    grant_key = f"commerce:{order.order_no}"[:80]
    bucket = db.scalar(
        select(AIWalletBucket).where(
            AIWalletBucket.user_id == user_id, AIWalletBucket.grant_key == grant_key
        )
    )
    if bucket is None:
        expires = utcnow() + timedelta(days=int(snapshot.get("token_valid_days") or 365))
        bucket = AIWalletBucket(
            user_id=user_id,
            grant_key=grant_key,
            scope="general",
            available=units,
            reserved=0,
            expires_at=expires,
        )
        db.add(bucket)
        db.flush()
        db.add(
            AIWalletEvent(
                bucket_id=bucket.id,
                actor_id=user_id,
                kind="grant",
                available_delta=units,
                reserved_delta=0,
            )
        )
    elif bucket.available != units:
        raise ApiError(409, 40901, "订单额度已发生变化，需人工核对")


def _fulfill(db, order):
    if order.fulfillment_status == "done":
        return
    if order.payment_status != "paid":
        raise ApiError(409, 40901, "订单未支付，不能履约")
    if order.coupon_id is not None and coupon.consume(db, order.order_no) != 1:
        # 券不在本单锁定状态（锁过期被释放/已被占用）：按折扣价履约即一券两用，
        # 拒绝履约交人工核对；订单保持 paid 未履约，不发放权益。
        raise ApiError(409, 40904, "该订单优惠券已被占用或失效，不能按折扣价履约，请人工核对")
    user = db.scalar(select(User).where(User.id == order.user_id).with_for_update())
    if user is None:
        raise ApiError(404, 40401, "用户不存在")
    snapshot = order.product_snapshot or {}
    kind = snapshot.get("kind")
    if kind == "membership":
        days = int(snapshot.get("days") or 0)
        if days <= 0:
            raise ApiError(500, 50001, "会员商品天数配置错误")
        base = user.vip_until if user.vip_until and user.vip_until > utcnow() else utcnow()
        user.vip_until = base + timedelta(days=days)
        user.vip_permanent = False
        user.vip_expiry_notified_until = None
        db.add(
            CommerceLedger(
                order_id=order.id,
                account="membership",
                direction="credit",
                amount_cents=order.amount_cents,
                units=days,
                memo=f"会员开通 {days} 天",
            )
        )
    elif kind == "token":
        _grant_token(db, user.id, order, snapshot)
        db.add(
            CommerceLedger(
                order_id=order.id,
                account="token",
                direction="credit",
                amount_cents=order.amount_cents,
                units=int(snapshot.get("token_units") or 0),
                memo="Token 加量包发放",
            )
        )
    else:
        raise ApiError(500, 50001, "商品类型配置错误")
    db.add(
        CommerceLedger(
            order_id=order.id,
            account="cash",
            direction="credit",
            amount_cents=order.amount_cents,
            memo="订单实收",
        )
    )
    order.fulfillment_status = "done"
    order.fulfilled_at = utcnow()
    order.status = "fulfilled"
    db.commit()


def cancel_order(db, settings, user, order_no):
    """用户取消未发起支付的订单，释放折扣券。"""
    _write(db)
    order = _get_order(db, order_no)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "订单不存在")
    if order.payment_status != "pending" or order.status != "pending":
        raise ApiError(409, 40901, "已发起支付或已处理的订单不能取消")
    order.status = "closed"
    order.payment_status = "closed"
    order.closed_at = utcnow()
    coupon.release(db, order.order_no)
    db.commit()
    return order


def mark_paid(
    db,
    settings,
    *,
    provider,
    order_no,
    provider_trade_no,
    event_id,
    amount_cents,
    currency,
    payload,
):
    """支付成功统一入口；金额/币种/归属校验通过后只履约一次。"""
    if not event_id or not provider_trade_no:
        raise ApiError(400, 40001, "支付回调缺少事件或流水标识")
    _write(db)
    order = _get_order(db, order_no)
    if order.status in {"closed", "refunded"}:
        raise ApiError(409, 40901, "订单已关闭，支付回调不能履约，请人工核对")
    existing_event = db.scalar(
        select(CommercePaymentEvent).where(
            CommercePaymentEvent.provider == provider,
            CommercePaymentEvent.event_id == event_id,
        )
    )
    if existing_event is not None:
        # 事件必须绑定同一订单：同一 event_id 指向其他订单属重放/串单，拒绝。
        if existing_event.order_id != order.id:
            raise ApiError(409, 40901, "支付事件不属于该订单")
        if order.payment_status == "paid" and order.fulfillment_status != "done":
            _fulfill(db, order)
        return order
    if amount_cents != order.amount_cents or currency != order.currency:
        raise ApiError(400, 40001, "支付金额或币种与订单不一致")
    if order.payment_status == "paid":
        # 已支付订单只接受同一流水的重复通知（幂等）；第二笔不同流水
        # 是重复扣款，拒绝入账并交人工退款核对，不得再次履约。
        paid_payment = db.scalar(
            select(CommercePayment).where(
                CommercePayment.order_id == order.id,
                CommercePayment.provider == provider,
                CommercePayment.provider_trade_no == provider_trade_no,
                CommercePayment.status.in_(["paid", "refunded"]),
            )
        )
        if paid_payment is None:
            raise ApiError(409, 40901, "订单已支付，重复支付流水请人工核对退款")
        if order.fulfillment_status != "done":
            _fulfill(db, order)
        return order
    payment = db.scalar(
        select(CommercePayment).where(
            CommercePayment.provider == provider,
            CommercePayment.provider_trade_no == provider_trade_no,
        )
    )
    if payment is None:
        # 微信 Native 下单时本地流水号是商户订单号，回调才带回微信支付单号；
        # 复用同一订单的待支付流水，避免同一笔支付出现两条记录。
        payment = db.scalar(
            select(CommercePayment).where(
                CommercePayment.provider == provider,
                CommercePayment.order_id == order.id,
                CommercePayment.status == "pending",
            )
        )
        if payment is not None:
            payment.provider_trade_no = provider_trade_no
    if payment is None:
        payment = CommercePayment(
            order_id=order.id,
            provider=provider,
            provider_trade_no=provider_trade_no,
            amount_cents=amount_cents,
            currency=currency,
            status="paid",
            payment_url="",
            request_payload={},
            callback_payload=payload,
            verified_at=utcnow(),
        )
        db.add(payment)
        db.flush()
    elif payment.order_id != order.id:
        raise ApiError(409, 40901, "支付流水不属于该订单")
    payment.status = "paid"
    payment.callback_payload = payload
    payment.verified_at = utcnow()
    if order.payment_status != "paid":
        order.payment_status = "paid"
        order.paid_at = utcnow()
        order.status = "paid"
    db.add(
        CommercePaymentEvent(
            provider=provider,
            event_id=event_id,
            order_id=order.id,
            payload=payload,
        )
    )
    db.commit()
    _fulfill(db, order)
    return order


def pay_sandbox(db, settings, user, order_no):
    mode = payment_mode(db, settings)
    if settings.environment == "production" or mode != "sandbox":
        raise ApiError(403, 40301, "沙箱支付未开放")
    order = _get_order(db, order_no)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "订单不存在")
    trade_no = "SBX" + order.order_no
    return mark_paid(
        db,
        settings,
        provider="sandbox",
        order_no=order.order_no,
        provider_trade_no=trade_no,
        event_id=f"sandbox:{order.order_no}",
        amount_cents=order.amount_cents,
        currency=order.currency,
        payload={"provider": "sandbox", "order_no": order.order_no},
    )


def handle_webhook(db, settings, provider, *, headers=None, raw_body="", params=None):
    """真实支付回调入口：验签、解密、金额核验后统一走 mark_paid。"""
    mode = payment_mode(db, settings)
    if mode != provider:
        raise ApiError(503, 50301, "当前支付渠道未启用")
    if not settings.commerce_online_enabled:
        raise ApiError(503, 50303, "在线支付总开关未开启，真实扣费保持关闭")
    try:
        adapter = payment_adapters.adapter_for(settings, provider)
        if provider == "wechat":
            event = adapter.verify_webhook(headers or {}, raw_body)
        else:
            event = adapter.verify_webhook(params or {})
    except payment_adapters.PaymentError as exc:
        raise ApiError(400, 40001, str(exc)) from exc
    if not event.paid:
        return {"received": True, "paid": False, "order_no": event.order_no}
    if not event.order_no:
        raise ApiError(400, 40001, "支付回调缺少订单号")
    order = mark_paid(
        db,
        settings,
        provider=provider,
        order_no=event.order_no,
        provider_trade_no=event.provider_trade_no,
        event_id=event.event_id,
        amount_cents=event.amount_cents,
        currency=event.currency,
        payload=event.payload,
    )
    return {"received": True, "paid": True, "order_no": order.order_no}


def list_user_orders(db, user_id, limit=50):
    rows = db.scalars(
        select(CommerceOrder)
        .where(CommerceOrder.user_id == user_id)
        .order_by(CommerceOrder.id.desc())
        .limit(limit)
    ).all()
    return [order_payload(row, include_payments=True, db=db) for row in rows]


def request_refund(db, user, order_no, reason, amount_cents=None):
    _write(db)
    order = _get_order(db, order_no)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "订单不存在")
    if order.status not in {"paid", "fulfilled", "partially_refunded"}:
        raise ApiError(409, 40901, "订单当前状态不可申请退款")
    refundable = order.amount_cents - order.refunded_cents
    amount = refundable if amount_cents is None else amount_cents
    if amount <= 0 or amount > refundable:
        raise ApiError(400, 40001, "退款金额超出可退范围")
    existing = db.scalar(
        select(CommerceRefund).where(
            CommerceRefund.order_id == order.id,
            CommerceRefund.status.in_(["requested", "approved", "processing"]),
        )
    )
    if existing is not None:
        raise ApiError(409, 40901, "已有退款申请在处理中")
    row = CommerceRefund(
        refund_no=_refund_no(),
        order_id=order.id,
        user_id=user.id,
        amount_cents=amount,
        reason=reason,
        status="requested",
    )
    db.add(row)
    db.commit()
    return row


def _refund_revoke_units(db, order, refund, account, total_units):
    """本次退款应收回的权益单位数（按累计退款比例，幂等防重复扣）。

    累计目标 = 总权益 * 累计退款额 / 订单金额（向下取整，全额退款时
    恰好收回全部）；本次增量 = 累计目标 - 历史退款流水已收回单位数。
    因此部分退款只收回对应比例，后续退款只补差额；存量已全额收回的
    订单后续退款增量为 0，不会二次扣。
    """
    if total_units <= 0:
        return 0
    if order.amount_cents <= 0:
        target = total_units
    else:
        cumulative = min(order.amount_cents, order.refunded_cents + refund.amount_cents)
        target = total_units * cumulative // order.amount_cents
    already = db.scalar(
        select(func.coalesce(func.sum(CommerceLedger.units), 0)).where(
            CommerceLedger.order_id == order.id,
            CommerceLedger.account == account,
            CommerceLedger.direction == "debit",
            CommerceLedger.refund_id.is_not(None),
        )
    )
    return max(0, target - int(already or 0))


def _reverse_fulfillment(db, refund, order):
    snapshot = order.product_snapshot or {}
    user = db.scalar(
        select(User)
        .where(User.id == order.user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if snapshot.get("kind") == "membership":
        total_days = int(snapshot.get("days") or 0)
        days = _refund_revoke_units(db, order, refund, "membership", total_days)
        if days and user.vip_until:
            user.vip_until = max(utcnow(), user.vip_until - timedelta(days=days))
        db.add(
            CommerceLedger(
                order_id=order.id,
                refund_id=refund.id,
                account="membership",
                direction="debit",
                amount_cents=refund.amount_cents,
                units=days,
                memo="退款按比例收回会员天数",
            )
        )
    elif snapshot.get("kind") == "token":
        total_units = int(snapshot.get("token_units") or 0)
        units = _refund_revoke_units(db, order, refund, "token", total_units)
        grant_key = f"commerce:{order.order_no}"[:80]
        bucket = db.scalar(
            select(AIWalletBucket)
            .where(AIWalletBucket.user_id == user.id, AIWalletBucket.grant_key == grant_key)
            .execution_options(populate_existing=True)
        )
        if bucket is None or bucket.available < units:
            raise ApiError(409, 40901, "Token 可用额度不足以按退款比例收回，请人工处理")
        if units:
            bucket.available -= units
            db.add(
                AIWalletEvent(
                    bucket_id=bucket.id,
                    actor_id=user.id,
                    kind="refund",
                    available_delta=-units,
                    reserved_delta=0,
                )
            )
        db.add(
            CommerceLedger(
                order_id=order.id,
                refund_id=refund.id,
                account="token",
                direction="debit",
                amount_cents=refund.amount_cents,
                units=units,
                memo="退款按比例收回 Token",
            )
        )
    db.add(
        CommerceLedger(
            order_id=order.id,
            refund_id=refund.id,
            account="cash",
            direction="debit",
            amount_cents=refund.amount_cents,
            memo="渠道退款",
        )
    )


def _assert_refundable_fulfillment(db, refund):
    """在线退款发起前先做本地可逆性检查，避免渠道已退款但权益收不回。"""
    order = db.scalar(select(CommerceOrder).where(CommerceOrder.id == refund.order_id))
    snapshot = order.product_snapshot or {}
    if snapshot.get("kind") != "token":
        return
    user = db.scalar(select(User).where(User.id == order.user_id))
    grant_key = f"commerce:{order.order_no}"[:80]
    bucket = db.scalar(
        select(AIWalletBucket).where(
            AIWalletBucket.user_id == user.id, AIWalletBucket.grant_key == grant_key
        )
    )
    total_units = int(snapshot.get("token_units") or 0)
    units = _refund_revoke_units(db, order, refund, "token", total_units)
    if bucket is None or bucket.available < units:
        raise ApiError(409, 40901, "Token 可用额度不足以按退款比例收回，请人工处理")


def _settle_refund_success(db, refund, provider_refund_no):
    """原子抢占退款单后才收回权益与记账，同一退款事件重复处理幂等。

    并发/重复调用时只有一个事务的条件 UPDATE 命中（rowcount=1），
    其余看到 success 后直接返回，不二次扣权益、不重复记现金流水。
    抢占、权益收回、订单累计退款额在同一事务内，失败整体回滚，
    退款单回到处理前状态可重试。
    """
    if refund.status == "success":
        return refund
    _write(db)
    claimed_at = utcnow()
    result = db.execute(
        update(CommerceRefund)
        .where(
            CommerceRefund.id == refund.id,
            CommerceRefund.status.notin_(["success", "rejected"]),
        )
        .values(
            status="success",
            provider_refund_no=provider_refund_no,
            completed_at=claimed_at,
            updated_at=claimed_at,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        db.expire(refund)
        if refund.status == "success":
            return refund
        raise ApiError(409, 40901, "退款单已处理")
    db.expire(refund)
    try:
        order = db.scalar(
            select(CommerceOrder)
            .where(CommerceOrder.id == refund.order_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        payment = db.scalar(
            select(CommercePayment)
            .where(CommercePayment.order_id == order.id, CommercePayment.status == "paid")
            .order_by(CommercePayment.id.desc())
            .execution_options(populate_existing=True)
        )
        _reverse_fulfillment(db, refund, order)
        order.refunded_cents += refund.amount_cents
        order.status = (
            "refunded" if order.refunded_cents >= order.amount_cents else "partially_refunded"
        )
        if payment is not None and order.status == "refunded":
            payment.status = "refunded"
        db.commit()
    except Exception:
        db.rollback()
        raise
    return refund


def _request_online_refund(db, settings, refund, payment, order):
    adapter = payment_adapters.adapter_for(settings, payment.provider)
    _assert_refundable_fulfillment(db, refund)
    try:
        result = adapter.create_refund(
            order.order_no,
            refund.refund_no,
            refund.amount_cents,
            order.amount_cents,
            refund.reason,
        )
    except payment_adapters.PaymentError as exc:
        refund.status = "failed"
        db.commit()
        raise ApiError(503, 50302, str(exc)) from exc
    if result.amount_cents and result.amount_cents != refund.amount_cents:
        refund.status = "failed"
        db.commit()
        raise ApiError(502, 50201, "渠道退款金额与申请金额不一致，请人工核对")
    refund.provider_refund_no = result.provider_refund_no
    if result.status == "success":
        return _settle_refund_success(db, refund, result.provider_refund_no)
    refund.status = "processing"
    db.commit()
    return refund


def review_refund(db, settings, admin, refund_no, decision, note=""):
    if decision not in {"approve", "reject"}:
        raise ApiError(400, 40001, "未知的退款审核决定")
    _write(db)
    refund = db.scalar(select(CommerceRefund).where(CommerceRefund.refund_no == refund_no))
    if refund is None:
        raise ApiError(404, 40401, "退款单不存在")
    if refund.status not in {"requested", "failed"}:
        raise ApiError(409, 40901, "退款单已处理")
    if decision == "reject":
        refund.status = "rejected"
        refund.reviewer_id = admin.id
        refund.review_note = note
        refund.reviewed_at = utcnow()
        db.commit()
        return refund
    order = db.scalar(select(CommerceOrder).where(CommerceOrder.id == refund.order_id))
    payment = db.scalar(
        select(CommercePayment)
        .where(CommercePayment.order_id == order.id, CommercePayment.status == "paid")
        .order_by(CommercePayment.id.desc())
    )
    refund.reviewer_id = admin.id
    refund.review_note = note
    refund.reviewed_at = utcnow()
    if payment is not None and payment.provider in REAL_PROVIDERS:
        return _request_online_refund(db, settings, refund, payment, order)
    if payment is None:
        raise ApiError(409, 40901, "订单无已支付流水，不能结算退款，请人工核对")
    if payment.provider != "sandbox":
        raise ApiError(409, 40901, "人工订单退款请走线下退款流程")
    refund.status = "processing"
    db.flush()
    _settle_refund_success(db, refund, "SBXRF" + refund.refund_no)
    return refund


def sync_refund(db, settings, admin, refund_no):
    """查询渠道退款结果；仅处理异步 processing 单，成功后才收回权益。"""
    _write(db)
    refund = db.scalar(select(CommerceRefund).where(CommerceRefund.refund_no == refund_no))
    if refund is None:
        raise ApiError(404, 40401, "退款单不存在")
    if refund.status not in {"processing", "failed"}:
        raise ApiError(409, 40901, "退款单当前状态无需同步")
    order = db.scalar(select(CommerceOrder).where(CommerceOrder.id == refund.order_id))
    payment = db.scalar(
        select(CommercePayment)
        .where(CommercePayment.order_id == order.id, CommercePayment.status == "paid")
        .order_by(CommercePayment.id.desc())
    )
    if payment is None or payment.provider not in REAL_PROVIDERS:
        raise ApiError(409, 40901, "该退款单不是在线渠道退款")
    try:
        result = payment_adapters.adapter_for(settings, payment.provider).query_refund(
            refund.refund_no
        )
    except payment_adapters.PaymentError as exc:
        raise ApiError(503, 50302, str(exc)) from exc
    if result.amount_cents and result.amount_cents != refund.amount_cents:
        refund.status = "failed"
        db.commit()
        raise ApiError(502, 50201, "渠道退款金额与申请金额不一致，请人工核对")
    if result.status == "success":
        return _settle_refund_success(db, refund, result.provider_refund_no)
    if result.status == "failed":
        refund.status = "failed"
        db.commit()
    return refund


def refund_payload(row, db=None):
    order_no = None
    if db is not None:
        order = db.get(CommerceOrder, row.order_id)
        order_no = order.order_no if order else None
    return {
        "refund_no": row.refund_no,
        "order_no": order_no,
        "amount_cents": row.amount_cents,
        "status": row.status,
        "reason": row.reason,
        "review_note": row.review_note,
        "provider_refund_no": row.provider_refund_no,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "completed_at": row.completed_at.isoformat() if row.completed_at else None,
    }


def admin_orders(db, limit=100):
    rows = db.scalars(select(CommerceOrder).order_by(CommerceOrder.id.desc()).limit(limit)).all()
    return [order_payload(row, include_payments=True, db=db) for row in rows]


def admin_refunds(db, limit=100):
    rows = db.scalars(select(CommerceRefund).order_by(CommerceRefund.id.desc()).limit(limit)).all()
    orders = {
        row.id: row.order_no
        for row in db.scalars(
            select(CommerceOrder).where(CommerceOrder.id.in_([r.order_id for r in rows] or [-1]))
        ).all()
    }
    data = []
    for row in rows:
        item = refund_payload(row, db)
        item["order_no"] = orders.get(row.order_id, "")
        data.append(item)
    return data


def finance_summary(db):
    paid = db.scalar(
        select(func.coalesce(func.sum(CommerceOrder.amount_cents), 0)).where(
            CommerceOrder.payment_status == "paid"
        )
    )
    refunded = db.scalar(
        select(func.coalesce(func.sum(CommerceRefund.amount_cents), 0)).where(
            CommerceRefund.status == "success"
        )
    )
    manual_paid = db.scalar(
        select(func.coalesce(func.sum(CommerceManualLedger.amount_cents), 0)).where(
            CommerceManualLedger.account == "cash",
            CommerceManualLedger.direction == "credit",
        )
    )
    manual_refunded = db.scalar(
        select(func.coalesce(func.sum(CommerceManualLedger.amount_cents), 0)).where(
            CommerceManualLedger.account == "cash",
            CommerceManualLedger.direction == "debit",
        )
    )
    orders = db.scalar(select(func.count(CommerceOrder.id))) or 0
    fulfilled = (
        db.scalar(
            select(func.count(CommerceOrder.id)).where(CommerceOrder.fulfillment_status == "done")
        )
        or 0
    )
    manual_orders = db.scalar(select(func.count(CommerceManualOrder.id))) or 0
    manual_fulfilled = (
        db.scalar(
            select(func.count(CommerceManualOrder.id)).where(
                CommerceManualOrder.status == "fulfilled"
            )
        )
        or 0
    )
    total_paid = int(paid or 0) + int(manual_paid or 0)
    total_refunded = int(refunded or 0) + int(manual_refunded or 0)
    return {
        "orders": int(orders) + int(manual_orders),
        "online_orders": int(orders),
        "manual_orders": int(manual_orders),
        "fulfilled": int(fulfilled) + int(manual_fulfilled),
        "online_fulfilled": int(fulfilled),
        "manual_fulfilled": int(manual_fulfilled),
        "paid_cents": total_paid,
        "online_paid_cents": int(paid or 0),
        "manual_paid_cents": int(manual_paid or 0),
        "refunded_cents": total_refunded,
        "online_refunded_cents": int(refunded or 0),
        "manual_refunded_cents": int(manual_refunded or 0),
        "net_cents": total_paid - total_refunded,
        "currency": "CNY",
        "note": "实收与退款来自在线/人工流水；不等于利润，未扣渠道手续费。",
    }
