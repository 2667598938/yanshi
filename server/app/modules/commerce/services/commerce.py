"""会员/Token 商品、订单、支付回调、履约、退款与财务流水。

边界：
- 真实微信/支付宝适配器需要商户凭证；未配置时明确 503，不伪造支付成功。
- sandbox 只在非 production 且 Owner 显式把 payment_mode 设为 sandbox 时可用。
- 支付成功以经过校验的回调/主动查单为事实源；订单只履约一次。
"""

import json
import secrets
from datetime import UTC, timedelta
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError

from app.database import begin_development_transaction
from app.errors import ApiError
from app.infra.services.transient import digest
from app.models import (
    CommerceLedger,
    CommerceOrder,
    CommercePayment,
    CommercePaymentEvent,
    CommerceProduct,
    CommerceRefund,
    Config,
    User,
)
from app.models.ai import AIWalletBucket, AIWalletEvent
from app.models.commerce import MembershipTerm
from app.models.operations import CommerceManualLedger, CommerceManualOrder
from app.modules.account.services.workspace import commit_workspace
from app.modules.commerce.services import coupon, credits, ledger, payment_adapters, terms
from app.modules.commerce.services.billing import VIP_PLANS_DEFAULT
from app.time import utcnow

MODES = {"disabled", "manual", "sandbox", "wechat", "alipay"}
REAL_PROVIDERS = {"wechat", "alipay"}
PAYMENT_LINK_SECONDS = 900


def _write(db):
    if (
        db.get_bind().dialect.name == "sqlite"
        and not db.connection().connection.driver_connection.in_transaction
    ):
        begin_development_transaction(db)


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
    db.flush()


def _order_no():
    return "YS" + utcnow().strftime("%Y%m%d") + secrets.token_hex(4).upper()


def _refund_no():
    # RF 后原为八位日期。V 标识本版申请必须有原交易凭据。
    return "RFV" + utcnow().strftime("%Y%m%d") + secrets.token_hex(4).upper()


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


def product_payload(row, *, admin=False):
    payload = {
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
    if row.kind == "token":
        payload["token_valid_days"] = None
        if admin:
            payload["gift_valid_days"] = row.token_valid_days
    elif months := terms.plan_months(row.sku, row.days):
        payload["calendar_months"] = months
        if payload["description"] == f"有效期 {row.days} 天，到期不自动续费。":
            payload["description"] = f"有效期 {months} 个月，到期不自动续费。"
    return payload


def list_products(db, *, include_inactive=False):
    query = select(CommerceProduct).order_by(CommerceProduct.sort_order, CommerceProduct.id)
    if not include_inactive:
        query = query.where(CommerceProduct.active == 1)
    return [product_payload(row, admin=include_inactive) for row in db.scalars(query).all()]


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
        refunds = db.execute(
            select(CommerceRefund, _has_difference())
            .where(CommerceRefund.order_id == row.id)
            .order_by(CommerceRefund.id)
        ).all()
        data["refunds"] = [
            {
                "refund_no": r.refund_no,
                "benefit_reconciliation_pending": r.status == "processing" and difference,
                "amount_cents": r.amount_cents,
                "status": r.status,
                "reason": r.reason,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r, difference in refunds
            if r.user_id == row.user_id
        ]
        data["refund_quote"] = _refund_quote(db, row, refunds, payments)
    return data


def _get_order(db, order_no, *, lock=False):
    query = select(CommerceOrder).where(CommerceOrder.order_no == order_no)
    if lock:
        _write(db)
        query = query.with_for_update().execution_options(populate_existing=True)
    row = db.scalar(query)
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


def check_purchase(db, product, user):
    """Both order paths hold the buyer lock before checking the same SKU limit."""
    if product.kind == "membership":
        terms.require_eligible(user)
    if product.audience in {"new_user", "existing_user"}:
        recent = (utcnow() - user.created_at).days <= 7
        if recent != (product.audience == "new_user"):
            raise ApiError(403, 40301, "当前商品不面向该用户开放")
    if not product.purchase_limit_per_user:
        return
    manual = db.scalar(
        select(func.count(CommerceManualOrder.id)).where(
            CommerceManualOrder.user_id == user.id,
            CommerceManualOrder.product_id == product.id,
            CommerceManualOrder.status.notin_(["cancelled", "rejected", "closed"]),
        )
    )
    online = db.scalar(
        select(func.count(CommerceOrder.id)).where(
            CommerceOrder.user_id == user.id,
            CommerceOrder.product_id == product.id,
            CommerceOrder.status != "closed",
        )
    )
    if manual + online >= product.purchase_limit_per_user:
        raise ApiError(409, 40901, "该商品已达到购买次数上限")


def create_order(db, settings, user, sku, idempotency_key, coupon_code=""):
    _write(db)
    if not purchasable(db, settings):
        raise ApiError(403, 40301, "购买暂未开放，请使用邀请码或等待管理员开启")
    db.refresh(user, with_for_update=True)
    existing = db.scalar(
        select(CommerceOrder).where(
            CommerceOrder.user_id == user.id,
            CommerceOrder.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        coupon.check_order_replay(existing, sku, coupon_code)
        return existing
    product = db.scalar(
        select(CommerceProduct).where(CommerceProduct.sku == sku, CommerceProduct.active == 1)
    )
    if product is None:
        raise ApiError(404, 40401, "商品不存在或已下架")
    check_purchase(db, product, user)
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
    db.flush()
    db.refresh(row)
    return row


def start_payment(db, settings, user, order_no, provider):
    mode = payment_mode(db, settings)
    _assert_provider(db, settings, provider, mode)
    order = _get_order(db, order_no, lock=True)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "订单不存在")
    if order.status in {"closed", "refunded"} or order.payment_status == "paid":
        raise ApiError(409, 40901, "订单当前状态不可支付")
    if order.product_snapshot.get("kind") == "membership":
        terms.require_eligible(user)
    if provider in REAL_PROVIDERS and order.amount_cents <= 0:
        raise ApiError(400, 40001, "零元订单不能发起在线支付，请使用免费权益或人工开通")
    if not purchasable(db, settings):
        raise ApiError(503, 50301, "当前支付渠道不可用")
    coupon.require_order_lock(db, order)
    pending = db.scalars(
        select(CommercePayment)
        .where(CommercePayment.order_id == order.id, CommercePayment.status == "pending")
        .limit(2)
    ).all()
    payment = pending[0] if pending else None
    now = int(utcnow().replace(tzinfo=UTC).timestamp())
    if payment is not None:
        if (
            len(pending) != 1
            or payment.provider != provider
            or payment.amount_cents != order.amount_cents
            or payment.currency != order.currency
        ):
            raise ApiError(409, 40901, "已有不一致的待付流水，请先核对")
        issued = payment.request_payload.get(
            "issued_at", int(payment.created_at.replace(tzinfo=UTC).timestamp())
        )
        if type(issued) is int and 0 <= now - issued < PAYMENT_LINK_SECONDS and payment.payment_url:
            return payment, PAYMENT_LINK_SECONDS - (now - issued)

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
    if payment is None:
        payment = CommercePayment(
            order_id=order.id,
            provider=provider,
            provider_trade_no=trade_no,
            amount_cents=order.amount_cents,
            currency=order.currency,
            status="pending",
        )
        db.add(payment)
    payment.payment_url = payment_url
    payment.request_payload = {**mode_payload, "issued_at": now}
    order.payment_status = "processing"
    # The route commits the intent and its audit together.
    db.flush()
    return payment, PAYMENT_LINK_SECONDS


def _fulfill(db, order):
    # The payment event is durable before fulfillment. Refresh after that commit
    # so a concurrent retry cannot grant the same paid order twice.
    order = _get_order(db, order.order_no, lock=True)
    if order.fulfillment_status == "done":
        return
    if order.payment_status != "paid":
        raise ApiError(409, 40901, "订单未支付，不能履约")
    user = db.scalar(
        select(User)
        .where(User.id == order.user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise ApiError(404, 40401, "用户不存在")
    coupon.require_order_lock(db, order, consume=True)
    snapshot = order.product_snapshot or {}
    kind = snapshot.get("kind")
    if kind == "membership":
        duration = terms.fulfill(db, user, order, "online", utcnow())
        days = snapshot["days"]
        db.add(
            CommerceLedger(
                order_id=order.id,
                account="membership",
                direction="credit",
                amount_cents=order.amount_cents,
                units=days,
                memo=f"会员开通 {duration}",
            )
        )
    elif kind == "token":
        credits.grant_order(db, order, utcnow())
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
    order = _get_order(db, order_no, lock=True)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "订单不存在")
    if order.payment_status != "pending" or order.status != "pending":
        raise ApiError(409, 40901, "已发起支付或已处理的订单不能取消")
    order.status = "closed"
    order.payment_status = "closed"
    order.closed_at = utcnow()
    coupon.release(db, order.order_no)
    db.flush()
    return order


def _paid_payments(db, order_id):
    return db.scalars(
        select(CommercePayment)
        .where(CommercePayment.order_id == order_id, CommercePayment.status == "paid")
        .limit(2)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()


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
    order = _get_order(db, order_no, lock=True)
    if order.status in {"closed", "refunded"}:
        raise ApiError(409, 40901, "订单已关闭，支付回调不能履约，请人工核对")
    if (
        type(amount_cents) is not int
        or amount_cents != order.amount_cents
        or currency != order.currency
    ):
        raise ApiError(400, 40001, "支付金额或币种与订单不一致")
    if (
        not event_id.strip()
        or not provider_trade_no.strip()
        or len(event_id) > 120
        or len(provider_trade_no) > 80
    ):
        raise ApiError(400, 40001, "支付事件或交易号无效")
    existing_event = db.scalar(
        select(CommercePaymentEvent).where(
            CommercePaymentEvent.provider == provider,
            CommercePaymentEvent.event_id == event_id,
        )
    )
    if existing_event is not None and existing_event.order_id != order.id:
        raise ApiError(409, 40901, "支付事件不属于该订单")

    # The payment may already be durable even if fulfillment was interrupted.
    # Match the one paid trade before accepting a retry or a new notification.
    paid = _paid_payments(db, order.id)
    if existing_event is not None or paid or order.payment_status == "paid":
        if (
            order.payment_status != "paid"
            or len(paid) != 1
            or paid[0].provider != provider
            or paid[0].provider_trade_no != provider_trade_no
            or paid[0].amount_cents != amount_cents
            or paid[0].currency != currency
        ):
            raise ApiError(409, 40901, "已付流水与回调不一致，请人工核对")
        if existing_event is not None:
            if order.fulfillment_status != "done":
                _fulfill(db, order)
            return order
        payment = paid[0]
    else:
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
    elif not paid:
        if (
            payment.order_id != order.id
            or payment.status != "pending"
            or payment.amount_cents != amount_cents
            or payment.currency != currency
        ):
            raise ApiError(409, 40901, "待付流水与订单不一致，请人工核对")
        payment.provider_trade_no = provider_trade_no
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
    try:
        db.commit()
    except IntegrityError as exc:
        # Separate orders have different row locks but share provider identifiers.
        db.rollback()
        if not db.scalar(
            select(CommercePaymentEvent.id).where(
                CommercePaymentEvent.provider == provider, CommercePaymentEvent.event_id == event_id
            )
        ) and not db.scalar(
            select(CommercePayment.id).where(
                CommercePayment.provider == provider,
                CommercePayment.provider_trade_no == provider_trade_no,
            )
        ):
            raise
        raise ApiError(409, 40901, "支付记录写入冲突，请核对渠道流水") from exc
    _fulfill(db, order)
    return order


def pay_sandbox(db, settings, user, order_no):
    mode = payment_mode(db, settings)
    if settings.environment == "production" or mode != "sandbox":
        raise ApiError(403, 40301, "沙箱支付未开放")
    order = _get_order(db, order_no, lock=True)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "订单不存在")
    if order.payment_status != "paid":
        coupon.require_order_lock(db, order)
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


def _consistent_partial_history(db, order, refunds, payment):
    # 旧单可没有申请记录，但已有的原交易或成功凭据必须逐笔一致。
    rows = {row.refund_no: row for row, _ in refunds if row.status == "success"}
    missing = {number for number in rows if number.startswith("RFV")}
    events = db.scalars(
        select(CommercePaymentEvent).where(
            CommercePaymentEvent.provider.in_((_REQUEST, _SUBMISSION, _DIFFERENCE)),
            CommercePaymentEvent.event_id.in_(rows),
        )
    )
    for event in events:
        row = rows[event.event_id]
        if event.provider == _REQUEST:
            missing.discard(row.refund_no)
        expected = _receipt if event.provider == _DIFFERENCE else _original_trade
        if event.order_id != order.id or event.payload != expected(order, row, payment):
            return False
    return not missing


def _refund_quote(db, order, refunds, payments):
    """申请上限只取原单实收与已成功退款。未确认的权益冲正仍须单独审核。"""
    review = {"state": "review", "amount_cents": None}
    if order.status not in {"paid", "fulfilled", "partially_refunded"}:
        return {"state": "closed", "amount_cents": None}
    paid = [p for p in payments if p.status == "paid"]
    if (
        order.payment_status != "paid"
        or len(paid) != 1
        or not paid[0].verified_at
        or not (paid[0].provider_trade_no or "").strip()
        or paid[0].amount_cents != order.amount_cents
        or paid[0].currency != order.currency
        or any(p.status == "refunded" for p in payments)
    ):
        return review
    receipts = set()
    settled = 0
    pending = False
    for row, difference in refunds:
        if row.user_id != order.user_id or (
            row.status != "success" and row.completed_at is not None
        ):
            return review
        if row.status == "rejected":
            if difference:
                return review
            continue
        if row.status != "success":
            pending = True
            continue
        receipt = (row.provider_refund_no or "").strip()
        if not receipt or receipt in receipts or not row.completed_at or row.amount_cents <= 0:
            return review
        receipts.add(receipt)
        settled += row.amount_cents
    if (
        settled != order.refunded_cents
        or settled >= order.amount_cents
        or bool(settled) != (order.status == "partially_refunded")
        or (settled and not _consistent_partial_history(db, order, refunds, paid[0]))
    ):
        return review
    if pending:
        return {"state": "pending", "amount_cents": None}
    if (order.product_snapshot or {}).get("kind") == "token" and db.scalar(
        select(AIWalletBucket.id).where(
            AIWalletBucket.user_id == order.user_id,
            AIWalletBucket.grant_key == f"commerce:{order.order_no}",
            ~AIWalletBucket.valid_at(utcnow()),
        )
    ) is not None:
        return review
    return {"state": "available", "amount_cents": order.amount_cents - settled}


def _check_partial_units(order, amount, refundable, units, prior):
    snapshot = order.product_snapshot or {}
    total = snapshot.get("token_units")
    if (
        order.fulfillment_status != "done"
        or snapshot.get("kind") != "token"
        or type(total) is not int
        or amount >= order.amount_cents
        or any(type(n) is not int or n <= 0 for n in prior)
    ):
        raise ApiError(409, 40901, "无法确认本单剩余权益，请人工核对")
    remaining = total - sum(prior)
    if not 0 < units <= remaining or (amount == refundable) != (units == remaining):
        raise ApiError(409, 40901, "请核对剩余金额和冲正额度，尾款须与剩余额度一起结清")


def request_refund(db, user, order_no, reason, amount_cents=None, benefit_units=None):
    order = _get_order(db, order_no, lock=True)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "订单不存在")
    # 与审核保持同一锁顺序。金额在提交时复核，不能直接采用页面上的旧试算。
    refunds = db.execute(
        select(CommerceRefund, _has_difference())
        .where(CommerceRefund.order_id == order.id)
        .with_for_update()
    ).all()
    payments = db.scalars(
        select(CommercePayment).where(CommercePayment.order_id == order.id).with_for_update()
    ).all()
    quote = _refund_quote(db, order, refunds, payments)
    if quote["state"] == "pending":
        raise ApiError(409, 40901, "已有退款申请，请核对或重试原申请")
    if quote["state"] == "review":
        raise ApiError(409, 40901, "支付或历史退款记录需要核对，请联系管理员")
    if quote["state"] != "available":
        raise ApiError(409, 40901, "订单当前状态不可申请退款")
    refundable = quote["amount_cents"]
    amount = refundable if amount_cents is None else amount_cents
    if amount <= 0 or amount > refundable:
        raise ApiError(400, 40001, "退款金额超出可退范围")
    if benefit_units is not None:
        if not any(p.status == "paid" and p.provider == "sandbox" for p in payments):
            raise ApiError(409, 40901, "仅支持沙箱原单部分额度冲正")
        prior = [r.benefit_units for r, _ in refunds if r.status == "success"]
        _check_partial_units(order, amount, refundable, benefit_units, prior)
    row = CommerceRefund(
        benefit_units=benefit_units,
        refund_no=_refund_no(),
        order_id=order.id,
        user_id=user.id,
        amount_cents=amount,
        reason=reason,
        status="requested",
    )
    db.add(row)
    db.flush()
    # 申请与渠道提交是两个时点。即使金额相同，审核也不能改用另一笔实收。
    paid = next(payment for payment in payments if payment.status == "paid")
    db.add(
        CommercePaymentEvent(
            provider=_REQUEST,
            event_id=row.refund_no,
            order_id=order.id,
            payload=_original_trade(order, row, paid),
        )
    )
    return row


def _reverse_fulfillment(db, order, refund, *, prior=()):
    snapshot = order.product_snapshot or {}
    user = db.scalar(
        select(User)
        .where(User.id == order.user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if snapshot.get("kind") == "membership":
        days = int(snapshot.get("days") or 0)
        terms.reverse(db, user, order, "online")
        db.add(
            CommerceLedger(
                order_id=order.id,
                refund_id=refund.id,
                account="membership",
                direction="debit",
                amount_cents=refund.amount_cents,
                units=days,
                memo="退款收回会员天数",
            )
        )
    elif snapshot.get("kind") == "token":
        units = int(snapshot.get("token_units") or 0)
        bucket = credits.refundable(db, order, "commerce", units, refund=refund, prior=prior)
        if refund.amount_cents < order.amount_cents:
            units = refund.benefit_units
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
                memo="退款收回 Token",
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


def _locked_refund(db, refund_no):
    """Lock the same order as request_refund before evaluating any refund state."""
    _write(db)
    result = db.execute(
        select(CommerceOrder, CommerceRefund)
        .join(CommerceRefund, CommerceRefund.order_id == CommerceOrder.id)
        .where(CommerceRefund.refund_no == refund_no)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if result is None:
        raise ApiError(404, 40401, "退款单不存在")
    return result


def _sandbox_reversal(db, order, refund):
    """Only a fully evidenced sandbox history can authorize another token debit."""
    error = ApiError(409, 40901, "部分冲正与原交易、退款凭据或权益流水不符")
    if (
        refund.status != "requested"
        or refund.held_units
        or refund.provider_refund_no
        or refund.user_id != order.user_id
        or not refund.refund_no.startswith("RFV")
        or order.fulfillment_status != "done"
        or order.product_snapshot.get("kind") != "token"
    ):
        raise error
    others = db.execute(
        select(CommerceRefund, _has_difference())
        .where(CommerceRefund.order_id == order.id, CommerceRefund.id != refund.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    payments = db.scalars(
        select(CommercePayment)
        .where(CommercePayment.order_id == order.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    quote = _refund_quote(db, order, others, payments)
    if quote["state"] != "available" or not 0 < refund.amount_cents <= quote["amount_cents"]:
        raise error
    payment = next(p for p in payments if p.status == "paid")
    if payment.provider != "sandbox" or any(diff or r.held_units for r, diff in others):
        raise error
    prior = [r for r, _ in others if r.status == "success"]
    if any(r.provider_refund_no != "SBXRF" + r.refund_no for r in prior):
        raise error
    rows = [*prior, refund]
    if any(
        not r.refund_no.startswith("RFV") or not r.benefit_units or r.benefit_units < 0
        for r in rows
    ):
        raise error
    expected = {r.refund_no: _original_trade(order, r, payment) for r in rows}
    events = db.scalars(
        select(CommercePaymentEvent)
        .where(
            CommercePaymentEvent.event_id.in_(expected),
            CommercePaymentEvent.provider.in_((_REQUEST, _SUBMISSION, _DIFFERENCE)),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    for event in events:
        if (
            event.provider != _REQUEST
            or event.order_id != order.id
            or expected.pop(event.event_id, None) != event.payload
        ):
            raise error
    if expected:
        raise error
    entries = db.scalars(
        select(CommerceLedger)
        .where(CommerceLedger.order_id == order.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    if ledger.evidence(order, [e for e in entries if e.direction == "credit"]) != "matched":
        raise error
    debits = {
        (r.id, account): (r.amount_cents, units)
        for r in prior
        for account, units in (("cash", 0), ("token", r.benefit_units))
    }
    for entry in entries:
        if entry.direction == "credit":
            continue
        if entry.direction != "debit" or debits.pop((entry.refund_id, entry.account), None) != (
            entry.amount_cents,
            entry.units,
        ):
            raise error
    reversed_units = [r.benefit_units for r in prior]
    if debits:
        raise error
    _check_partial_units(
        order, refund.amount_cents, quote["amount_cents"], refund.benefit_units, reversed_units
    )
    return _settle_refund_success(
        db, order, refund, payment, "SBXRF" + refund.refund_no, prior=reversed_units
    )


def _paid_for_refund(db, order, refund, *, pin=False):
    # There is no partial benefit reversal rule. Keep the application for review.
    if (
        order.user_id != refund.user_id
        or refund.completed_at is not None
        or order.status != "fulfilled"
        or order.payment_status != "paid"
        or order.fulfillment_status != "done"
        or order.refunded_cents != 0
        or refund.amount_cents != order.amount_cents
        or refund.amount_cents <= 0
    ):
        raise ApiError(409, 40901, "仅支持已履约订单的全额自动退款，请人工核对")
    # 旧单汇总字段可能没有随早期退款更新。不能用一次新的全额冲正覆盖历史事实。
    if db.scalar(
        select(CommerceRefund.id)
        .where(
            CommerceRefund.order_id == order.id,
            CommerceRefund.id != refund.id,
            (CommerceRefund.status != "rejected")
            | CommerceRefund.completed_at.is_not(None)
            | _has_difference(),
        )
        .limit(1)
    ) or db.scalar(
        select(CommercePayment.id)
        .where(CommercePayment.order_id == order.id, CommercePayment.status == "refunded")
        .limit(1)
    ):
        raise ApiError(409, 40901, "同单有其他退款或已退流水，请人工对账")
    payments = _paid_payments(db, order.id)
    if (
        len(payments) != 1
        or not payments[0].verified_at
        or not payments[0].provider_trade_no.strip()
        or payments[0].amount_cents != order.amount_cents
        or payments[0].currency != order.currency
        or payments[0].provider not in REAL_PROVIDERS | {"sandbox"}
    ):
        raise ApiError(409, 40901, "无法核实唯一已付流水，请人工核对")
    # 旧单只核已有事件，不由当前流水反推历史申请。新单分别核对申请与发送依据。
    events = db.scalars(
        select(CommercePaymentEvent)
        .where(
            CommercePaymentEvent.provider.in_((_REQUEST, _SUBMISSION)),
            CommercePaymentEvent.event_id == refund.refund_no,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    original = _original_trade(order, refund, payments[0])
    if refund.refund_no.startswith("RFV") and not any(e.provider == _REQUEST for e in events):
        raise ApiError(409, 40901, "未找到原退款申请凭据，请人工核对")
    if any(event.order_id != order.id or event.payload != original for event in events):
        raise ApiError(409, 40901, "原退款交易已变化，请人工对账")
    submitted = any(event.provider == _SUBMISSION for event in events)
    if pin and not submitted and payments[0].provider in REAL_PROVIDERS:
        db.add(
            CommercePaymentEvent(
                provider=_SUBMISSION,
                event_id=refund.refund_no,
                order_id=order.id,
                payload=original,
            )
        )
    return payments[0]


def _assert_refundable_fulfillment(db, order, refund=None):
    """Hold the wallet owner's lock during submission, as for AI reservations."""
    ledger.require_original(db, order)
    snapshot = order.product_snapshot or {}
    if snapshot.get("kind") == "membership" and int(snapshot.get("days") or 0) > 0:
        user = db.scalar(
            select(User)
            .where(User.id == order.user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        terms.verify(db, user, order, "online")
        return
    units = int(snapshot.get("token_units") or 0)
    if snapshot.get("kind") != "token" or units <= 0:
        raise ApiError(409, 40901, "无法核实订单权益，请人工核对")
    db.scalar(select(User.id).where(User.id == order.user_id).with_for_update())
    credits.refundable(db, order, "commerce", units, refund=refund)


def _settle_refund_success(db, order, refund, payment, provider_refund_no, *, prior=()):
    _reverse_fulfillment(db, order, refund, prior=prior)
    refund.held_units = 0
    refund.status = "success"
    refund.provider_refund_no = provider_refund_no
    refund.completed_at = utcnow()
    order.refunded_cents += refund.amount_cents
    if order.refunded_cents < order.amount_cents:
        order.status = "partially_refunded"
    else:
        order.status = "refunded"
        payment.status = "refunded"
    db.flush()
    return refund


# 申请、正式提交及已确认的差异分别登记。外部回调只能写真实渠道命名空间。
_REQUEST = "refund_request"
_SUBMISSION = "refund_submission"
_DIFFERENCE = "refund_difference"


def _difference(db, refund):
    return db.scalar(
        select(CommercePaymentEvent).where(
            CommercePaymentEvent.provider == _DIFFERENCE,
            CommercePaymentEvent.event_id == refund.refund_no,
        )
    )


def _receipt(order, refund, payment):
    # 只保留核对原交易和原权益需要的字段，不存第三方原始响应。
    product = order.product_snapshot if isinstance(order.product_snapshot, dict) else {}
    return {
        "order_no": order.order_no,
        "user_id": order.user_id,
        **(
            {"benefit_units": refund.benefit_units}
            if refund.benefit_units is not None and refund.amount_cents < order.amount_cents
            else {}
        ),
        "refund_id": refund.id,
        "payment_id": payment.id,
        "provider": payment.provider,
        "trade_no": payment.provider_trade_no,
        "provider_refund_no": refund.provider_refund_no,
        "amount_cents": refund.amount_cents,
        "currency": payment.currency,
        "kind": product.get("kind"),
        "days": product.get("days"),
        "token_units": product.get("token_units"),
    }


def _original_trade(order, refund, payment):
    data = _receipt(order, refund, payment)
    # 申请时渠道退款号可能尚不存在，后续在退款单上单独校验。
    del data["provider_refund_no"]
    return data


def _record_difference(db, order, refund, original, provider_refund_no):
    # 只保留发出请求时的原交易，绝不拿返回时可能已更换的流水填充回执。
    refund.status = "processing"
    refund.provider_refund_no = provider_refund_no
    db.add(
        CommercePaymentEvent(
            provider=_DIFFERENCE,
            event_id=refund.refund_no,
            order_id=order.id,
            payload={**original, "provider_refund_no": provider_refund_no},
        )
    )
    db.flush()
    return refund


def _wait_record(db, number):
    return db.scalar(
        select(CommercePaymentEvent)
        .where(
            CommercePaymentEvent.provider == "refund_wait", CommercePaymentEvent.event_id == number
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _dispatch(db, request, refund):
    # 和渠道前的授权复核、冻结一并提交。仅记录随机代次，不依赖短租约判断调用已结束。
    record = _wait_record(db, refund.refund_no)
    if record is None:
        record = CommercePaymentEvent(
            provider="refund_wait", event_id=refund.refund_no, order_id=refund.order_id, payload=[]
        )
        db.add(record)
    token = secrets.token_hex(16)
    record.payload = [*record.payload, token]
    number = refund.refund_no
    commit_workspace(db, request)
    request.state.refund_call = number, token


def finish_call(db, request):
    # 成功、失败或异常返回都只撤下本代。进程中断留下的未知调用仍可查单核实成功，
    # 不能仅凭超时自动解除冻结或开放重发。
    call = getattr(request.state, "refund_call", None)
    if call:
        number, token = call
        db.rollback()
        _write(db)
        record = _wait_record(db, number)
        if record and token in record.payload:
            record.payload = [item for item in record.payload if item != token]
        db.commit()


def _apply_refund_result(db, order, refund, original, result, request, other_key):
    raw = result.raw
    if (
        not isinstance(raw, dict)
        or result.provider != original["provider"]
        or result.refund_no != refund.refund_no
        or not isinstance(result.provider_refund_no, str)
        or not result.provider_refund_no.strip()
        or len(result.provider_refund_no) > 80
        or (refund.provider_refund_no and result.provider_refund_no != refund.provider_refund_no)
        or result.status not in {"failed", "processing", "success"}
        or type(result.amount_cents) is not int
        or result.amount_cents != original["amount_cents"]
        # 自动冲正只支持原单全额。核对渠道原单总额，避免把部分退款当成全退。
        or (
            result.order_total_cents is not None
            and result.order_total_cents != original["amount_cents"]
        )
        or raw.get("out_trade_no", original["order_no"]) != original["order_no"]
        or raw.get("transaction_id", original["trade_no"]) != original["trade_no"]
        or raw.get("trade_no", original["trade_no"]) != original["trade_no"]
    ):
        raise ApiError(502, 50201, "渠道退款信息与原申请不一致，请人工核对")
    # 发送和查单可能同时等待渠道。失败不能提前解冻权益或开放驳回重发，
    # processing 也不能用暂时的渠道号遮蔽另一端随后到达的成功回执。
    if result.status != "success":
        record = _wait_record(db, refund.refund_no)
        if (
            not record
            or record.payload != [request.state.refund_call[1]]
            or request.app.state.transient.read_locked(db, other_key)
        ):
            raise ApiError(409, 40901, "原退款仍在核对中，请稍后同步原单")
    try:
        payment = _paid_for_refund(db, order, refund)
        if _original_trade(order, refund, payment) != original:
            raise ApiError(409, 40901, "原交易已变化，请人工核对")
        if result.status == "success":
            _assert_refundable_fulfillment(db, order, refund)
    except ApiError as exc:
        if exc.status != 409 or result.status != "success":
            raise
        return _record_difference(db, order, refund, original, result.provider_refund_no)
    if result.status == "success":
        return _settle_refund_success(db, order, refund, payment, result.provider_refund_no)
    refund.provider_refund_no = result.provider_refund_no
    if result.status == "failed":
        refund.held_units = 0
    refund.status = result.status
    db.flush()
    return refund


def review_key(refund_no):
    return "refund-review:" + digest(refund_no)


def query_key(refund_no):
    return "refund-query:" + digest(refund_no)


def review_refund(db, request, admin, refund_no, decision, note="", benefit_units=None):
    """返回退款单及是否已向外部渠道发出请求。"""
    settings = request.app.state.settings
    order, refund = _locked_refund(db, refund_no)
    if (
        refund.status not in {"requested", "failed"}
        or refund.completed_at is not None
        or _difference(db, refund) is not None
    ):
        raise ApiError(409, 40901, "退款单已处理")
    record = _wait_record(db, refund_no)
    if (record and record.payload) or request.app.state.transient.read_locked(
        db, query_key(refund_no)
    ):
        raise ApiError(409, 40901, "正在核对原退款单，请稍后刷新")
    refund.reviewer_id = admin.id
    refund.review_note = note
    refund.reviewed_at = utcnow()
    if decision == "reject":
        refund.status = "rejected"
        db.flush()
        return refund, False
    if benefit_units != refund.benefit_units and (
        benefit_units is not None or refund.amount_cents < order.amount_cents
    ):
        raise ApiError(409, 40901, "须确认申请时的原单冲正额度")
    if benefit_units is not None and refund.amount_cents < order.amount_cents:
        if settings.environment == "production":
            raise ApiError(403, 40301, "生产环境禁止沙箱退款")
        return _sandbox_reversal(db, order, refund), False
    payment = _paid_for_refund(db, order, refund, pin=True)
    _assert_refundable_fulfillment(db, order)
    if payment.provider == "sandbox":
        if settings.environment == "production":
            raise ApiError(403, 40301, "生产环境禁止沙箱退款")
        return _settle_refund_success(db, order, refund, payment, "SBXRF" + refund.refund_no), False
    try:
        adapter = payment_adapters.adapter_for(settings, payment.provider)
    except payment_adapters.PaymentError as exc:
        raise ApiError(503, 50302, str(exc)) from exc
    # 请求发出前持久化在途状态并冻结对应桶。渠道无回执时只能查询该笔，不能再次发起。
    args = (
        order.order_no,
        refund.refund_no,
        refund.amount_cents,
        order.amount_cents,
        refund.reason,
    )
    original = _original_trade(order, refund, payment)
    if order.product_snapshot.get("kind") == "token":
        # The order-level freeze excludes the original bucket from all spending.
        # Do not also reserve it as an AI run. Rechecking a failure cannot recreate this hold.
        refund.held_units = order.product_snapshot["token_units"]
    refund.status = "processing"
    _dispatch(db, request, refund)
    try:
        result = adapter.create_refund(*args)
    except payment_adapters.PaymentError as exc:
        raise ApiError(503, 50302, "退款结果待核对，请同步原退款单，不要重复提交") from exc
    order, refund = _locked_refund(db, refund_no)
    # 发送期间另一连接可能已查到成功，权益待核对的单据仍会显示 processing。
    if refund.status != "processing" or _difference(db, refund) is not None:
        raise ApiError(409, 40901, "退款状态已变化，请刷新")
    row = _apply_refund_result(db, order, refund, original, result, request, query_key(refund_no))
    return row, True


def sync_refund(db, request, refund_no):
    """Only a verified response to this refund can change the order and its benefits."""
    order, refund = _locked_refund(db, refund_no)
    if refund.status not in {"processing", "failed"}:
        raise ApiError(409, 40901, "退款单当前状态无需同步")
    payment = _paid_for_refund(db, order, refund)
    event = _difference(db, refund)
    if event is not None:
        if (
            refund.status != "processing"
            or event.order_id != order.id
            or event.payload != _receipt(order, refund, payment)
        ):
            raise ApiError(409, 40901, "原交易与差异记录不符，请人工核对")
        _assert_refundable_fulfillment(db, order, refund)
        return _settle_refund_success(db, order, refund, payment, refund.provider_refund_no), False
    if payment.provider not in REAL_PROVIDERS:
        raise ApiError(409, 40901, "该退款单不是在线渠道退款")
    # 不跨渠道调用持锁。返回时只允许消费同一申请、同一交易、同一状态的结果。
    original = _original_trade(order, refund, payment)
    try:
        adapter = payment_adapters.adapter_for(request.app.state.settings, payment.provider)
        if refund.status == "failed":
            # 复查旧失败时和重新提交一样先冻结，超时、矛盾回执或进程退出都不能恢复重发资格。
            # 允许查明已发生的成功事实，原权益若已用则另记差异。
            db.scalar(select(User.id).where(User.id == order.user_id).with_for_update())
            refund.status = "processing"
        expected = (refund.status, refund.reviewed_at, refund.provider_refund_no)
        _dispatch(db, request, refund)
        result = adapter.query_refund(refund_no)
    except payment_adapters.PaymentError as exc:
        raise ApiError(503, 50302, str(exc)) from exc
    order, refund = _locked_refund(db, refund_no)
    if (
        expected != (refund.status, refund.reviewed_at, refund.provider_refund_no)
        or _difference(db, refund) is not None
    ):
        raise ApiError(409, 40901, "退款状态已变化，请刷新")
    row = _apply_refund_result(db, order, refund, original, result, request, review_key(refund_no))
    return row, True


def _membership_evidence(row, order, term, permanent, until):
    if not order or row.user_id != order.user_id:
        return "mismatch"
    snapshot = order.product_snapshot or {}
    if snapshot.get("kind") == "membership":
        return terms.evidence(term, row.user_id, permanent, until, snapshot)
    return None


def refund_payload(row, db=None, *, order_no=None, pending=False, membership=None, original=None):
    if db is not None:
        order = db.get(CommerceOrder, row.order_id)
        order_no = order.order_no if order else None
        pending = row.status == "processing" and _difference(db, row) is not None
        if order:
            if row.status not in {"success", "rejected"}:
                original = ledger.for_page(db, [order])[order.id]
            term = db.get(MembershipTerm, ("online", order_no))
            user = db.get(User, order.user_id)
            membership = _membership_evidence(row, order, term, user.vip_permanent, user.vip_until)
    return {
        "cursor": row.id,
        "membership_evidence": membership,
        "ledger_evidence": original,
        "refund_no": row.refund_no,
        "benefit_units": row.benefit_units,
        "benefit_reconciliation_pending": pending,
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


def _pending_difference():
    return (CommerceRefund.status == "processing") & _has_difference()


def _has_difference():
    return (
        select(CommercePaymentEvent.id)
        .where(
            CommercePaymentEvent.provider == _DIFFERENCE,
            CommercePaymentEvent.event_id == CommerceRefund.refund_no,
        )
        .exists()
    )


def _waiting(days):
    return (
        (CommerceRefund.status == "processing")
        & ~_pending_difference()
        & (
            func.coalesce(CommerceRefund.reviewed_at, CommerceRefund.created_at)
            <= utcnow() - timedelta(days=days)
        )
    )


def admin_refunds(db, limit=100, differences_only=False, before_id=None, waiting_days=None):
    query = (
        select(
            CommerceRefund,
            CommerceOrder,
            _pending_difference(),
            MembershipTerm,
            User.vip_permanent,
            User.vip_until,
        )
        .select_from(CommerceRefund)
        .join(CommerceOrder, CommerceOrder.id == CommerceRefund.order_id)
        .join(User, User.id == CommerceOrder.user_id)
        .outerjoin(
            MembershipTerm,
            (MembershipTerm.source == "online")
            & (MembershipTerm.order_no == CommerceOrder.order_no),
        )
    )
    if differences_only:
        query = query.where(_pending_difference())
    if waiting_days is not None:
        # 人工筛选，不改变退款时限、权益或重试资格。已确定渠道结果的差异另列。
        query = query.where(_waiting(waiting_days))
    if before_id is not None:
        query = query.where(CommerceRefund.id < before_id)
    rows = db.execute(query.order_by(CommerceRefund.id.desc()).limit(limit)).all()
    originals = ledger.for_page(
        db, (order for row, order, *_ in rows if row.status not in {"success", "rejected"})
    )
    return [
        refund_payload(
            row,
            order_no=order.order_no,
            pending=pending,
            original=originals.get(order.id) if row.status not in {"success", "rejected"} else None,
            membership=_membership_evidence(row, order, term, permanent, until),
        )
        for row, order, pending, term, permanent, until in rows
    ]


def finance_summary(db):
    paid = db.scalar(
        select(func.coalesce(func.sum(CommerceOrder.amount_cents), 0)).where(
            CommerceOrder.payment_status == "paid"
        )
    )
    # 三类金额共享一次语句快照，避免核对完成恰好发生在两次汇总之间。
    amount = CommerceRefund.amount_cents
    waiting = _waiting(7)
    settled, pending, overdue_count, overdue_amount = db.execute(
        select(
            func.coalesce(func.sum(case((CommerceRefund.status == "success", amount), else_=0)), 0),
            func.coalesce(func.sum(case((_pending_difference(), amount), else_=0)), 0),
            func.count(case((waiting, 1))),
            func.coalesce(func.sum(case((waiting, amount), else_=0)), 0),
        ).select_from(CommerceRefund)
    ).one()
    refunded = int(settled) + int(pending)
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
        "pending_reconciliation_cents": int(pending or 0),
        "unconfirmed_over_7_days": {
            "count": int(overdue_count),
            "amount_cents": int(overdue_amount),
        },
        "manual_refunded_cents": int(manual_refunded or 0),
        "net_cents": total_paid - total_refunded,
        "currency": "CNY",
        "note": "实收与退款来自在线/人工流水；不等于利润，未扣渠道手续费。",
    }
