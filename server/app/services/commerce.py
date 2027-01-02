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

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..database import begin_development_transaction
from ..errors import ApiError
from ..models import (
    Audit,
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
from ..models.commerce import CommerceCheck
from ..models.operations import CommerceManualLedger, CommerceManualOrder
from ..serializers import iso
from ..time import utcnow
from . import ai_billing_gate, coupon, payment_adapters
from .billing import VIP_PLANS_DEFAULT, is_legacy_permanent

MODES = {"disabled", "manual", "sandbox", "wechat", "alipay"}
REAL_PROVIDERS = {"wechat", "alipay"}
PAYMENT_EXCEPTIONS = {"duplicate_paid", "paid_after_close"}
MEMBERSHIP_REVIEW = "commerce.refund.membership_review"
MEMBERSHIP_RECONCILED = "commerce.refund.reconciled."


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
        # Explicit null is frozen into new purchase snapshots. Existing
        # positive durations and the original gift setting remain intact.
        "token_valid_days": None if row.kind == "token" else row.token_valid_days,
        "active": bool(row.active),
        "sort_order": row.sort_order,
        "version": row.version,
    }
    if admin and row.kind == "token":
        payload["gift_valid_days"] = row.token_valid_days
    return payload


def _eligible_audience(product, user):
    if product.audience == "all":
        return True
    new = (utcnow() - user.created_at).days <= 7
    return (product.audience == "new_user") == new


def _purchase_counts(db, user, ids):
    counts = {}
    if ids:
        for model in (CommerceManualOrder, CommerceOrder):
            rows = db.execute(
                select(model.product_id, func.count(model.id))
                .where(
                    model.user_id == user.id,
                    model.product_id.in_(ids),
                    model.status.notin_(["cancelled", "rejected", "closed"]),
                )
                .group_by(model.product_id)
            )
            for product_id, count in rows:
                counts[product_id] = counts.get(product_id, 0) + count
    return counts


def list_products(db, *, include_inactive=False, user=None):
    query = select(CommerceProduct).order_by(
        CommerceProduct.featured.desc(), CommerceProduct.sort_order, CommerceProduct.id
    )
    if not include_inactive:
        query = query.where(CommerceProduct.active == 1)
    rows = db.scalars(query).all()
    if user is None:
        return [product_payload(row, admin=include_inactive) for row in rows]
    rows = [row for row in rows if _eligible_audience(row, user)]
    counts = _purchase_counts(db, user, [row.id for row in rows if row.purchase_limit_per_user])
    return [
        dict(
            product_payload(row),
            limit_reached=bool(
                row.purchase_limit_per_user and counts.get(row.id, 0) >= row.purchase_limit_per_user
            ),
        )
        for row in rows
    ]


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
        "paid_at": iso(row.paid_at),
        "fulfilled_at": iso(row.fulfilled_at),
        "created_at": iso(row.created_at),
    }
    if include_payments and db is not None:
        data["coupon_expired"] = row.payment_status == "pending" and not coupon.reservation_valid(
            db, row
        )
        payments = db.scalars(
            select(CommercePayment)
            .where(
                CommercePayment.order_id == row.id,
                CommercePayment.status.not_in(PAYMENT_EXCEPTIONS),
            )
            .order_by(CommercePayment.id)
        ).all()
        data["payments"] = [
            {
                "provider": p.provider,
                "provider_trade_no": p.provider_trade_no,
                "status": p.status,
                "amount_cents": p.amount_cents,
                "resume_available": p.status == "pending"
                and bool(p.payment_url)
                and (p.provider == "sandbox" or payment_seconds(p) > 0),
                "payment_url": p.payment_url
                if p.status == "pending" and payment_seconds(p) > 0
                else "",
                "created_at": iso(p.created_at),
            }
            for p in payments
        ]
        refunds = db.execute(
            _refunds_with_credit()
            .where(CommerceRefund.order_id == row.id)
            .order_by(CommerceRefund.id)
        )
        now = utcnow()
        data["refunds"] = [
            {
                "refund_no": r.refund_no,
                "credit": _credit_terms(bucket, now),
                "benefit_units": r.benefit_units,
                "membership_review_required": r.membership_review_required,
                "held_units": r.held_units,
                "amount_cents": r.amount_cents,
                "status": r.status,
                "reason": r.reason,
                "created_at": iso(r.created_at),
            }
            for r, _, bucket in refunds
        ]
    return data


def _get_order(db, order_no, *, lock=False):
    stmt = select(CommerceOrder).where(CommerceOrder.order_no == order_no)
    row = db.scalar(
        stmt.with_for_update().execution_options(populate_existing=True) if lock else stmt
    )
    if row is None:
        raise ApiError(404, 40401, "订单不存在")
    return row


def _assert_provider(db, settings, provider, mode):
    if provider == "sandbox":
        if settings.environment == "production" or mode != "sandbox":
            raise ApiError(403, 40301, "沙箱支付未开放")
        return
    if provider == "wechat":
        configured = payment_adapters.WechatPayAdapter(settings).configured()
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


def purchasable(db, settings, *, mode=None):
    """在线支付购买入口；manual 模式走独立人工订单，不算在线可支付。"""
    mode = mode or payment_mode(db, settings)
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


def require_term_eligible(user):
    if is_legacy_permanent(user):
        raise ApiError(409, 40901, "当前账号为历史永久会员，不能开通限期会员，请联系管理员核对")


def lock_buyer(db, uid):
    # Authentication or a gift lookup may already have cached an older account.
    buyer = db.scalar(
        select(User)
        .where(User.id == uid)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if buyer is None:
        raise ApiError(404, 40401, "用户不存在")
    return buyer


def _check_pending_membership(db, order):
    if order.product_snapshot.get("kind") == "membership" and order.payment_status != "paid":
        require_term_eligible(lock_buyer(db, order.user_id))


def _check_purchase(db, product, user):
    if product.kind == "membership":
        require_term_eligible(user)
    if not _eligible_audience(product, user):
        raise ApiError(403, 40301, "这个商品暂不对你的账号开放")
    if product.purchase_limit_per_user:
        count = _purchase_counts(db, user, [product.id]).get(product.id, 0)
        if count >= product.purchase_limit_per_user:
            raise ApiError(409, 40901, "该商品已达到购买次数上限，请查看已有订单")


def _checkout(db, settings, user, sku, coupon_code, *, manual=None):
    mode = payment_mode(db, settings)
    if manual is not None and manual != (mode == "manual"):
        raise ApiError(403, 40301, "购买方式已变更，请刷新后重新选择")
    if mode != "manual" and not purchasable(db, settings, mode=mode):
        raise ApiError(403, 40301, "购买暂未开放，请使用邀请码或等待管理员开启")
    query = select(CommerceProduct).where(CommerceProduct.sku == sku, CommerceProduct.active == 1)
    product = db.scalar(query if manual is None else query.with_for_update(read=True))
    if product is None:
        raise ApiError(404, 40401, "商品不存在或已下架")
    if (product.days if product.kind == "membership" else product.token_units) <= 0:
        raise ApiError(409, 40901, "商品权益暂不可用，请联系客服")
    if product.kind == "token":
        ai_billing_gate.require_purchase(db, settings, user.id)
    _check_purchase(db, product, user)
    ticket, discount = coupon.quote(db, user, coupon_code, product.price_cents)
    amount = product.price_cents - discount
    if mode in REAL_PROVIDERS and amount <= 0:
        raise ApiError(400, 40001, "零元订单不能在线支付，请联系官方客服")
    terms = dict(
        payment_mode=mode,
        product_id=product.id,
        version=product.version,
        price_cents=product.price_cents,
        discount_cents=discount,
        amount_cents=amount,
        coupon_code=ticket.code if ticket else "",
    )
    return product, ticket, terms


def checkout_quote(db, settings, user, sku, coupon_code):
    product, _, terms = _checkout(db, settings, user, sku, coupon_code)
    return {"product": product_payload(product), "confirmation": terms}


def prepare_order(db, settings, user, sku, key, code, confirmation, *, manual):
    # 同一购买者的两种订单共用限购与重试检查。锁内重算，客户端金额只用于比对。
    _write(db)
    user = lock_buyer(db, user.id)
    for model in (CommerceManualOrder, CommerceOrder):
        old = db.scalar(select(model).where(model.user_id == user.id, model.idempotency_key == key))
        if old is None:
            continue
        if (
            manual != (model is CommerceManualOrder)
            or old.product_snapshot.get("sku") != sku
            or (old.coupon_code or "") != code.strip().upper()
        ):
            raise ApiError(409, 40901, "已有其他订单使用这次提交，请查看我的订单")
        return old, None, None, None

    product, ticket, terms = _checkout(db, settings, user, sku, code, manual=manual)
    if confirmation is not None and confirmation.model_dump() != terms:
        raise ApiError(409, 40901, "商品或优惠已变化，请重新确认订单")
    return None, product, ticket, terms["discount_cents"]


def create_order(db, settings, user, sku, idempotency_key, coupon_code="", confirmation=None):
    existing, product, locked_coupon, discount = prepare_order(
        db, settings, user, sku, idempotency_key, coupon_code, confirmation, manual=False
    )
    if existing is not None:
        return existing
    snapshot = product_payload(product)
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
        raise ApiError(409, 40901, "订单创建冲突，请重试") from None
    db.refresh(row)
    return row


def start_payment(db, settings, user, order_no, provider):
    mode = payment_mode(db, settings)
    _assert_provider(db, settings, provider, mode)
    _write(db)
    order = _get_order(db, order_no, lock=True)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "订单不存在")
    if order.status in {"closed", "refunded"} or order.payment_status == "paid":
        raise ApiError(409, 40901, "订单当前状态不可支付")
    if order.product_snapshot.get("kind") == "token":
        ai_billing_gate.require_purchase(db, settings, user.id)
    _check_pending_membership(db, order)
    if provider in REAL_PROVIDERS and order.amount_cents <= 0:
        raise ApiError(400, 40001, "零元订单不能发起在线支付，请使用免费权益或人工开通")
    if order.payment_status == "processing":
        payments = db.scalars(
            select(CommercePayment).where(
                CommercePayment.order_id == order.id, CommercePayment.status == "pending"
            )
        ).all()
        if len(payments) != 1 or payments[0].provider != provider:
            raise ApiError(409, 40901, "原支付正在核实，请勿换渠道重复付款")
        current = payments[0]
        if not current.payment_url or (provider in REAL_PROVIDERS and not payment_seconds(current)):
            raise ApiError(409, 40901, "支付结果待核实，请刷新订单或联系客服，请勿重复付款")
        coupon.retain(db, order)
        db.commit()
        return current
    if order.payment_status != "pending" or order.status != "pending":
        raise ApiError(409, 40901, "订单当前状态不可支付")
    coupon.retain(db, order)
    real = provider in REAL_PROVIDERS
    payment = CommercePayment(
        order_id=order.id,
        provider=provider,
        provider_trade_no=order.order_no if real else "SBX" + secrets.token_hex(12).upper(),
        amount_cents=order.amount_cents,
        currency=order.currency,
        status="pending",
        payment_url="" if real else f"/orders/{order.order_no}?sandbox=1",
        request_payload={
            "mode": "online" if real else "sandbox",
            "order_no": order.order_no,
            "provider": provider,
        },
    )
    order.payment_status = "processing"
    db.add(payment)
    # 渠道超时也可能已受理。先保存商户单号，后续只核对这一笔。
    db.commit()
    if not real:
        return payment
    try:
        adapter = payment_adapters.adapter_for(settings, provider)
        title = (order.product_snapshot or {}).get("title", "研时会员")
        intent = (
            adapter.create_native(order_no, order.amount_cents, title)
            if provider == "wechat"
            else adapter.create_page(order_no, order.amount_cents, title)
        )
    except payment_adapters.PaymentError as exc:
        raise ApiError(503, 50302, "支付请求结果待核实，请刷新订单或联系客服") from exc
    _write(db)
    order = _get_order(db, order_no, lock=True)
    if order.payment_status != "processing" or intent.trade_no != order_no:
        raise ApiError(409, 40901, "支付状态已变化，请刷新原订单")
    payment.payment_url = intent.payment_url
    db.commit()
    return payment


def payment_seconds(payment):
    return max(0, int((payment.created_at + timedelta(minutes=15) - utcnow()).total_seconds()))


def grant_order_tokens(db, order, *, manual=False):
    user_id = order.user_id
    snapshot = order.product_snapshot
    units = int(snapshot.get("token_units") or 0)
    if units <= 0:
        raise ApiError(500, 50001, "Token 商品配置错误")
    # Missing days on old snapshots historically meant 365 days. Only
    # explicit null on a purchase authorizes a non-expiring grant.
    days = snapshot.get("token_valid_days", 365)
    if manual and order.source == "gift" and days is None:
        raise ApiError(409, 40901, "赠送额度缺少有效期限，需人工核对")
    expires = None if days is None else utcnow() + timedelta(days=int(days or 365))
    prefix = "manual" if manual else "commerce"
    grant_key = f"{prefix}:{order.order_no}"[:80]
    bucket = db.scalar(
        select(AIWalletBucket).where(
            AIWalletBucket.user_id == user_id, AIWalletBucket.grant_key == grant_key
        )
    )
    if bucket is None:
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
    elif (
        bucket.available != units
        or bucket.reserved
        or (bucket.expires_at is None) != (expires is None)
        or bucket.scope != "general"
    ):
        raise ApiError(409, 40901, "订单额度已发生变化，需人工核对")


def _fulfill(db, order):
    _write(db)
    order = _get_order(db, order.order_no, lock=True)
    if order.fulfillment_status == "done":
        return
    if order.payment_status != "paid":
        raise ApiError(409, 40901, "订单未支付，不能履约")
    if order.refunded_cents or db.scalar(
        select(CommerceRefund.id).where(
            CommerceRefund.order_id == order.id,
            CommerceRefund.status.in_(["requested", "approved", "processing"]),
        )
    ):
        raise ApiError(409, 40901, "该订单正在退款或已退款，不能重复履约")
    user = lock_buyer(db, order.user_id)
    snapshot = order.product_snapshot or {}
    kind = snapshot.get("kind")
    if kind == "membership":
        days = int(snapshot.get("days") or 0)
        if days <= 0:
            raise ApiError(500, 50001, "会员商品天数配置错误")
        require_term_eligible(user)
        base = user.vip_until if user.vip_until and user.vip_until > utcnow() else utcnow()
        user.vip_until = base + timedelta(days=days)
        user.vip_source_order_no = order.order_no
        order.membership_granted_until = user.vip_until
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
        grant_order_tokens(db, order)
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
    coupon.consume(db, order)
    order.fulfillment_status = "done"
    order.fulfilled_at = utcnow()
    order.status = "fulfilled"
    db.commit()


def cancel_order(db, settings, user, order_no):
    """用户取消未发起支付的订单，释放折扣券。"""
    _write(db)
    order = _get_order(db, order_no, lock=True)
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


def _record_exception(db, order, provider, trade_no, event_id, payload, source):
    # 使用交易唯一键占位，异常款与原支付、原退款和履约资格分开。
    original = db.scalar(
        select(CommercePayment).where(
            CommercePayment.order_id == order.id,
            CommercePayment.status.in_(["paid", "refunded"]),
        )
    )
    closed = order.status == "closed"
    if provider not in REAL_PROVIDERS or (
        not closed
        and (not original or original.provider not in REAL_PROVIDERS or not original.verified_at)
    ):
        raise ApiError(409, 40901, "缺少可核对的原渠道支付记录")
    now = utcnow()
    status = "paid_after_close" if closed else "duplicate_paid"
    payment = CommercePayment(
        order_id=order.id,
        provider=provider,
        provider_trade_no=trade_no,
        amount_cents=order.amount_cents,
        currency=order.currency,
        status=status,
        callback_payload=payload,
        verified_at=now,
        created_at=now,
    )
    db.add(payment)
    db.flush()
    db.add(
        CommerceCheck(
            subject=f"payment-{payment.id}",
            day=now.date().isoformat(),
            order_no=order.order_no,
            refund_no="",
            provider=provider,
            status=status,
            checked_at=now,
            snapshot=dict(
                local_status=order.status,
                local_cents=order.amount_cents,
                currency=order.currency,
                fulfillment=order.fulfillment_status,
                closed_at=iso(order.closed_at),
                original_provider=original.provider if original else None,
                trade_no=original.provider_trade_no if original else None,
                remote_trade=trade_no,
                remote_cents=payment.amount_cents,
                remote_status=payload.get("trade_state")
                or payload.get("trade_status")
                or "SUCCESS",
                source=source,
                event_id=event_id,
            ),
        )
    )


def _confirm_payment(db, order, provider, trade_no, payload):
    if order.status != "pending" or order.payment_status not in {"pending", "processing"}:
        raise ApiError(409, 40901, "订单状态不允许支付")
    if provider in REAL_PROVIDERS:
        payment = _pending_online_payment(db, order)
        if payment.provider != provider or order.payment_status != "processing":
            raise ApiError(409, 40901, "无对应渠道待支付记录，请人工核对")
    else:
        payment = db.scalar(
            select(CommercePayment).where(
                CommercePayment.order_id == order.id, CommercePayment.status == "pending"
            )
        )
        if payment and payment.provider != provider:
            raise ApiError(409, 40901, "原渠道正在核实，请勿重复支付")
        if not payment:
            payment = CommercePayment(
                order_id=order.id,
                provider=provider,
                amount_cents=order.amount_cents,
                currency=order.currency,
            )
    coupon.retain(db, order)
    payment.provider_trade_no = trade_no
    payment.status = "paid"
    payment.callback_payload = payload
    payment.verified_at = utcnow()
    db.add(payment)
    order.payment_status = "paid"
    order.paid_at = payment.verified_at
    order.status = "paid"


def _stage_payment(db, provider, event, source, *, exceptions_only=False):
    """在订单锁下合并渠道交易与通知。由调用方提交后再决定能否履约。"""
    order_no, provider_trade_no, event_id = event.order_no, event.provider_trade_no, event.event_id
    amount_cents, currency, payload = event.amount_cents, event.currency, event.payload
    if (
        not event.paid
        or provider not in REAL_PROVIDERS | {"sandbox"}
        or not isinstance(provider_trade_no, str)
        or not provider_trade_no.strip()
        or len(provider_trade_no) > 80
        or not isinstance(event_id, str)
        or not event_id.strip()
        or len(event_id) > 120
    ):
        raise ApiError(400, 40001, "支付事件标识无效")
    _write(db)
    order = _get_order(db, order_no, lock=True)
    if (
        type(amount_cents) is not int
        or amount_cents != order.amount_cents
        or (provider in REAL_PROVIDERS and amount_cents <= 0)
        or currency != order.currency
    ):
        raise ApiError(400, 40001, "支付金额或币种与订单不一致")
    payment = db.scalar(
        select(CommercePayment)
        .where(
            CommercePayment.provider == provider,
            CommercePayment.provider_trade_no == provider_trade_no,
        )
        .execution_options(populate_existing=True)
    )
    if payment and (
        payment.order_id != order.id
        or payment.amount_cents != amount_cents
        or payment.currency != currency
    ):
        raise ApiError(409, 40901, "渠道流水与原订单不一致")
    known = payment is not None and payment.status in {"paid", "refunded"} | PAYMENT_EXCEPTIONS
    prior = db.scalar(
        select(CommercePaymentEvent).where(
            CommercePaymentEvent.provider == provider,
            CommercePaymentEvent.event_id == event_id,
        )
    )
    if prior:
        # 旧事件没有交易号，当时仅可能绑定该订单的正常到账。
        bound = prior.payload.get("provider_trade_no")
        if (
            not known
            or prior.order_id != order.id
            or "refund_no" in prior.payload
            or (
                bound != provider_trade_no
                and (bound is not None or payment.status in PAYMENT_EXCEPTIONS)
            )
        ):
            raise ApiError(409, 40901, "重复支付事件与原始交易不一致")
    exceptional = order.status in {"closed", "refunded"} or order.payment_status == "paid"
    if exceptions_only and (known or not exceptional):
        return order, False
    fulfill = known and payment.status == "paid" and order.status == "paid"
    if not known:
        if exceptional:
            if payment:
                raise ApiError(409, 40901, "渠道交易号与已有流水冲突")
            _record_exception(db, order, provider, provider_trade_no, event_id, payload, source)
        else:
            _confirm_payment(db, order, provider, provider_trade_no, payload)
            fulfill = True
    if not prior:
        db.add(
            CommercePaymentEvent(
                provider=provider,
                event_id=event_id,
                order_id=order.id,
                payload={**payload, "provider_trade_no": provider_trade_no, "source": source},
            )
        )
    return order, fulfill


def stage_reconciliation_exception(db, provider, event):
    """对账任务只留异常证据，不确认原支付，不触发发放。"""
    _stage_payment(db, provider, event, "reconciliation", exceptions_only=True)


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
    source="webhook",
):
    event = payment_adapters.WebhookEvent(
        event_id, order_no, provider_trade_no, amount_cents, currency, True, payload
    )
    return _apply_payment_event(db, provider, event, source=source)


def _apply_payment_event(db, provider, event, *, source="webhook"):
    try:
        order, fulfill = _stage_payment(db, provider, event, source)
        db.commit()
    except IntegrityError as exc:
        # 两张订单并发争用同一事件或渠道交易号，不能把失败的落库应答为成功。
        db.rollback()
        raise ApiError(409, 40901, "支付事件或交易号冲突，请人工核对") from exc
    if fulfill:
        _fulfill(db, order)
    return order


def pay_sandbox(db, settings, user, order_no):
    _write(db)
    mode = payment_mode(db, settings)
    if settings.environment == "production" or mode != "sandbox":
        raise ApiError(403, 40301, "沙箱支付未开放")
    order = _get_order(db, order_no, lock=True)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "订单不存在")
    # Sandbox confirmation simulates a new payment. Keep settled receipts
    # replayable when the credit channel has subsequently closed.
    if order.status == "pending" and order.product_snapshot.get("kind") == "token":
        ai_billing_gate.require_purchase(db, settings, user.id)
    _check_pending_membership(db, order)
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
        source="sandbox",
    )


def _pending_online_payment(db, order):
    rows = db.scalars(
        select(CommercePayment)
        .where(CommercePayment.order_id == order.id)
        .execution_options(populate_existing=True)
    ).all()
    if len(rows) != 1:
        raise ApiError(409, 40901, "原支付流水不唯一，请联系客服核对")
    payment = rows[0]
    if (
        payment.status != "pending"
        or payment.provider not in REAL_PROVIDERS
        or payment.provider_trade_no != order.order_no
        or payment.amount_cents != order.amount_cents
        or payment.currency != order.currency
    ):
        raise ApiError(409, 40901, "原支付流水与订单不一致，请联系客服核对")
    return payment


def sync_payment(db, settings, user_id, order_no):
    """只查本人原渠道的未决交易。暂停新收款不阻断历史查单。"""
    _write(db)
    order = _get_order(db, order_no, lock=True)
    if order.user_id != user_id:
        raise ApiError(404, 40401, "订单不存在")
    if order.payment_status == "paid":
        if order.status == "paid" and order.fulfillment_status != "done":
            if not db.scalar(
                select(CommercePayment.id).where(
                    CommercePayment.order_id == order.id,
                    CommercePayment.status == "paid",
                    CommercePayment.verified_at.is_not(None),
                    CommercePayment.amount_cents == order.amount_cents,
                    CommercePayment.currency == order.currency,
                )
            ):
                raise ApiError(409, 40901, "缺少已核实的支付流水，请联系客服核对")
            _fulfill(db, order)
        return order
    if order.status != "pending" or order.payment_status != "processing":
        raise ApiError(409, 40901, "没有待核实的支付，请刷新订单")
    payment = _pending_online_payment(db, order)
    payment_id, provider = payment.id, payment.provider
    # 跨网络等待期间释放订单锁，让回调可以先落库。
    db.commit()
    db.expire(payment)
    try:
        event = payment_adapters.adapter_for(settings, provider).query(order_no)
    except payment_adapters.PaymentError as exc:
        raise ApiError(503, 50302, "暂时无法核实支付结果，请稍后刷新，切勿重复付款") from exc

    _write(db)
    order = _get_order(db, order_no, lock=True)
    if order.user_id != user_id:
        raise ApiError(404, 40401, "订单不存在")
    if order.payment_status == "processing" and order.status == "pending":
        current = _pending_online_payment(db, order)
        if current.id != payment_id or current.provider != provider:
            raise ApiError(409, 40901, "原支付流水已变化，请联系客服核对")
    elif not event.paid:
        return order
    # 并发回调可能已完成履约，签名查单返回的另一笔成功交易仍要独立核对。
    if (
        event.order_no != order_no
        or event.amount_cents != order.amount_cents
        or event.currency != order.currency
    ):
        raise ApiError(409, 40901, "渠道查单结果与原订单不一致，请联系客服核对")
    if not event.paid:
        return order
    return _apply_payment_event(db, provider, event, source="query")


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
    if isinstance(event, payment_adapters.RefundNotice):
        return _receive_refund(db, adapter, provider, event)
    if not event.paid:
        return {"received": True, "paid": False, "order_no": event.order_no}
    if not event.order_no:
        raise ApiError(400, 40001, "支付回调缺少订单号")
    order = _apply_payment_event(db, provider, event)
    return {"received": True, "paid": True, "order_no": order.order_no}


def list_user_orders(db, user_id, limit=50):
    rows = db.scalars(
        select(CommerceOrder)
        .where(CommerceOrder.user_id == user_id)
        .order_by(CommerceOrder.id.desc())
        .limit(limit)
    ).all()
    return [order_payload(row, include_payments=True, db=db) for row in rows]


def _remaining_units(db, order):
    if order.fulfillment_status != "done":
        return 0
    snapshot = order.product_snapshot
    kind = snapshot["kind"]
    if kind == "membership":
        # A damaged grant must not be interpreted as zero outstanding days.
        issued = snapshot.get("days")
        if type(issued) is not int or issued <= 0:
            raise ApiError(409, 40901, "原订单会员天数无法核实，请人工核对")
    else:
        issued = int(snapshot["token_units"])
    reversed_units = db.scalar(
        select(func.coalesce(func.sum(CommerceLedger.units), 0)).where(
            CommerceLedger.order_id == order.id,
            CommerceLedger.direction == "debit",
            CommerceLedger.account == kind,
        )
    )
    if not 0 <= reversed_units <= issued:
        raise ApiError(409, 40901, "原订单权益流水异常，请人工核对")
    # PostgreSQL returns NUMERIC for SUM(bigint), SQLite returns int.
    return issued - int(reversed_units)


def _original_bucket(db, order, *, lock=False):
    stmt = select(AIWalletBucket).where(
        AIWalletBucket.user_id == order.user_id,
        AIWalletBucket.grant_key == f"commerce:{order.order_no}",
    )
    if lock:
        db.scalar(select(User.id).where(User.id == order.user_id).with_for_update())
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return db.scalar(stmt)


def _refunds_with_credit():
    return (
        select(CommerceRefund, CommerceOrder, AIWalletBucket)
        .join_from(CommerceRefund, CommerceOrder, CommerceRefund.order_id == CommerceOrder.id)
        .outerjoin(
            AIWalletBucket,
            (AIWalletBucket.user_id == CommerceOrder.user_id)
            & (AIWalletBucket.grant_key == "commerce:" + CommerceOrder.order_no),
        )
    )


def _credit_terms(bucket, now):
    if bucket is None:
        return None
    return {"expires_at": iso(bucket.expires_at), "expired": not bucket.valid_at(now)}


def refund_preview(db, user, order_no):
    order = _get_order(db, order_no)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "订单不存在")
    if order.status not in {"paid", "fulfilled", "partially_refunded"}:
        raise ApiError(409, 40901, "订单当前状态不可试算")
    kind = order.product_snapshot["kind"]
    bucket = _original_bucket(db, order) if kind == "token" else None
    credit = _credit_terms(bucket, utcnow())
    return dict(
        credit=credit,
        order_no=order_no,
        kind=kind,
        remaining_cents=order.amount_cents - order.refunded_cents,
        remaining_units=_remaining_units(db, order),
        available_units=(0 if credit["expired"] else bucket.available) if credit else None,
    )


def _confirm_units(db, order, amount, units):
    if order.fulfillment_status != "done" and amount != order.amount_cents - order.refunded_cents:
        raise ApiError(409, 40901, "尚未履约，仅可申请全额退款")
    remaining = _remaining_units(db, order)
    if amount == order.amount_cents - order.refunded_cents:
        if units is not None and units != remaining:
            raise ApiError(409, 40901, "剩余权益已变更，请重新试算")
        return remaining
    if units is None or units < 0 or units > remaining:
        raise ApiError(400, 40001, "部分退款须明确本单拟收回的权益数量")
    return units


def request_refund(db, user, order_no, reason, amount_cents=None, benefit_units=None):
    _write(db)
    order = _get_order(db, order_no, lock=True)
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
        benefit_units=_confirm_units(db, order, amount, benefit_units),
        reason=reason,
        status="requested",
    )
    db.add(row)
    db.commit()
    return row


def _owns_membership_term(db, order, user, now):
    """Only the original grant, less proven reversals, may end at the current deadline."""
    deadline = order.membership_granted_until
    if (
        not deadline
        or not order.fulfilled_at
        or user.vip_source_order_no != order.order_no
        or is_legacy_permanent(user)
        or not user.vip_until
        or user.vip_until <= now
        or db.scalar(
            select(CommerceRefund.id).where(
                CommerceRefund.order_id == order.id,
                # A resolution never authorizes another debit. Either audit
                # alone must still protect the term after an incomplete restore.
                CommerceRefund.membership_review_required.is_(True)
                | CommerceRefund.refund_no.in_(
                    select(Audit.detail).where(Audit.action == MEMBERSHIP_REVIEW)
                )
                | select(Audit.id)
                .where(Audit.action == MEMBERSHIP_RECONCILED + CommerceRefund.refund_no)
                .exists(),
            )
        )
    ):
        return False
    credits = db.execute(
        select(CommerceLedger.units, CommerceLedger.amount_cents)
        .where(
            CommerceLedger.order_id == order.id,
            CommerceLedger.account == "membership",
            CommerceLedger.direction == "credit",
        )
        .limit(2)
    ).all()
    days = order.product_snapshot["days"]
    if credits != [(days, order.amount_cents)]:
        return False
    reversed_days = days - _remaining_units(db, order)
    return deadline - timedelta(days=reversed_days) == user.vip_until


def _reverse_membership(db, order, refund, user):
    now = utcnow()
    try:
        units = _confirm_units(db, order, refund.amount_cents, refund.benefit_units)
    except ApiError:
        # Another refund may have succeeded late and changed the remaining
        # units since dispatch. The channel's verified cash result still stands.
        units = None
    if units == 0:
        return
    if units is None or not _owns_membership_term(db, order, user, now):
        refund.membership_review_required = True
        db.add(
            Audit(
                user_id=order.user_id,
                action=MEMBERSHIP_REVIEW,
                detail=refund.refund_no,
            )
        )
        return
    remaining = _remaining_units(db, order) - units
    user.vip_until = max(now, user.vip_until - timedelta(days=units))
    if remaining and user.vip_until > now:
        user.vip_source_order_no = order.order_no
    db.add(
        CommerceLedger(
            order_id=order.id,
            refund_id=refund.id,
            account="membership",
            direction="debit",
            amount_cents=refund.amount_cents,
            units=units,
            memo="退款收回会员天数",
        )
    )


def _reverse_fulfillment(db, refund):
    order = db.scalar(select(CommerceOrder).where(CommerceOrder.id == refund.order_id))
    snapshot = order.product_snapshot or {}
    user = lock_buyer(db, order.user_id)
    if snapshot.get("kind") == "membership":
        _reverse_membership(db, order, refund, user)
    elif snapshot.get("kind") == "token" and (
        units := _confirm_units(db, order, refund.amount_cents, refund.benefit_units)
    ):
        _move_refund_tokens(db, order, refund, units, "refund")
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


def _move_refund_tokens(db, order, refund, units, action):
    """与 AI 消费串行，只冻结原购买桶，绝不借用其他预占。"""
    bucket = _original_bucket(db, order, lock=True)
    held = refund.held_units
    if not bucket or held not in (0, units) or bucket.reserved < held:
        raise ApiError(409, 40901, "原订单冻结记录异常，请人工核对")
    if action == "refund_hold":
        if not bucket.valid_at(utcnow()):
            raise ApiError(409, 40901, "原订单额度已过期，无法冻结，请人工核对退款")
        if held:
            raise ApiError(409, 40901, "退款已有冻结记录")
        available_delta, reserved_delta = -units, units
    elif action == "refund_free":
        # An old, time-limited purchase can expire while waiting for the
        # provider. Only the units held by this refund may leave reserved.
        if not bucket.valid_at(utcnow()):
            action = "expire"
            available_delta, reserved_delta = 0, -held
        else:
            available_delta, reserved_delta = held, -held
    else:
        # A late success after a failed refund no longer owns a reservation.
        # Never debit an expired balance just because cleanup has not run yet.
        if not held and not bucket.valid_at(utcnow()):
            raise ApiError(409, 40901, "原订单额度已过期且无冻结记录，请人工核对退款")
        available_delta, reserved_delta = held - units, -held
    if bucket.available + available_delta < 0:
        raise ApiError(409, 40901, "Token 已使用或预占，请人工处理")
    bucket.available += available_delta
    bucket.reserved += reserved_delta
    refund.held_units += reserved_delta
    db.add(
        AIWalletEvent(
            bucket_id=bucket.id,
            actor_id=order.user_id,
            kind=action,
            available_delta=available_delta,
            reserved_delta=reserved_delta,
        )
    )


def _fail_refund(db, order, refund):
    if refund.held_units:
        _move_refund_tokens(db, order, refund, refund.held_units, "refund_free")
    refund.status = "failed"


def _lock_refund(db, refund_no):
    _write(db)
    row = db.scalar(
        select(CommerceRefund)
        .where(CommerceRefund.refund_no == refund_no)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise ApiError(404, 40401, "退款单不存在")
    order = db.scalar(
        select(CommerceOrder)
        .where(CommerceOrder.id == row.order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    payment = db.scalar(
        select(CommercePayment)
        .where(
            CommercePayment.order_id == order.id, CommercePayment.status.in_(["paid", "refunded"])
        )
        .order_by(CommercePayment.id.desc())
    )
    return row, order, payment


def _receive_refund(db, adapter, provider, event):
    row, order, payment = _lock_refund(db, event.refund_no)
    if (
        not payment
        or payment.provider != provider
        or not row.reviewer_id
        or row.status not in {"processing", "success", "failed"}
        or event.order_no != order.order_no
        or event.provider_trade_no != payment.provider_trade_no
        or event.total_cents != order.amount_cents
        or payment.currency != order.currency
        or order.currency != "CNY"
        or (row.provider_refund_no and event.provider_refund_no != row.provider_refund_no)
        or (provider == "wechat" and event.amount_cents != row.amount_cents)
    ):
        raise ApiError(409, 40901, "渠道退款通知与原交易不一致")
    prior = db.scalar(
        select(CommercePaymentEvent).where(
            CommercePaymentEvent.provider == provider,
            CommercePaymentEvent.event_id == event.event_id,
        )
    )
    payload = {"refund_no": row.refund_no, "status": event.status}
    if prior:
        if prior.order_id != order.id or prior.payload != payload:
            raise ApiError(409, 40901, "退款通知标识冲突")
    else:
        status = event.status
        if status == "query" and row.status != "success":
            result = _query_refund(adapter, row, order, payment)
            status = result.status
        db.add(
            CommercePaymentEvent(
                provider=provider, event_id=event.event_id, order_id=order.id, payload=payload
            )
        )
        if row.status != "success":
            if status == "success":
                _settle_refund_success(db, row, event.provider_refund_no)
            elif status == "failed":
                _fail_refund(db, order, row)
        db.commit()
    return {"received": True, "paid": False, "order_no": order.order_no}


def validate_refund_result(result, refund, order, payment):
    raw = result.raw
    if (
        result.provider != payment.provider
        or result.refund_no != refund.refund_no
        or not result.provider_refund_no
        or type(result.amount_cents) is not int
        or result.amount_cents != refund.amount_cents
        or result.amount_cents <= 0
        or (refund.provider_refund_no and refund.provider_refund_no != result.provider_refund_no)
        or (payment.provider == "alipay" and result.provider_refund_no != payment.provider_trade_no)
        or (
            payment.provider == "wechat"
            and raw
            and (
                raw.get("out_trade_no") != order.order_no
                or raw.get("transaction_id") != payment.provider_trade_no
                or raw.get("amount", {}).get("total") != order.amount_cents
            )
        )
    ):
        raise ApiError(502, 50201, "渠道退款标识或金额与申请不一致，请人工核对")


def _query_refund(adapter, refund, order, payment):
    try:
        kwargs = {"order_no": order.order_no} if payment.provider == "alipay" else {}
        result = adapter.query_refund(refund.refund_no, **kwargs)
    except payment_adapters.PaymentError as exc:
        raise ApiError(503, 50302, str(exc)) from exc
    validate_refund_result(result, refund, order, payment)
    return result


def _settle_refund_success(db, refund, provider_refund_no):
    if refund.status == "success":
        return refund
    order = db.scalar(select(CommerceOrder).where(CommerceOrder.id == refund.order_id))
    payment = db.scalar(
        select(CommercePayment)
        .where(CommercePayment.order_id == order.id, CommercePayment.status == "paid")
        .order_by(CommercePayment.id.desc())
    )
    if (
        not payment
        or refund.amount_cents <= 0
        or refund.amount_cents + order.refunded_cents > order.amount_cents
    ):
        raise ApiError(409, 40901, "退款金额超出可退范围")
    _reverse_fulfillment(db, refund)
    refund.status = "success"
    refund.provider_refund_no = provider_refund_no
    refund.completed_at = utcnow()
    order.refunded_cents += refund.amount_cents
    order.status = (
        "refunded" if order.refunded_cents >= order.amount_cents else "partially_refunded"
    )
    if payment is not None:
        payment.status = "refunded" if order.status == "refunded" else payment.status
    db.commit()
    return refund


def _request_online_refund(db, settings, refund, payment, order):
    adapter = payment_adapters.adapter_for(settings, payment.provider)
    if order.product_snapshot["kind"] == "token" and refund.benefit_units:
        _move_refund_tokens(db, order, refund, refund.benefit_units, "refund_hold")
    # 先持久化发起意图。超时、进程退出或不一致结果只允许查单。
    args = (
        order.order_no,
        refund.refund_no,
        refund.amount_cents,
        order.amount_cents,
        refund.reason,
    )
    refund.status = "processing"
    db.commit()
    try:
        result = adapter.create_refund(*args)
    except payment_adapters.PaymentError as exc:
        raise ApiError(503, 50302, "退款结果待核对，请同步渠道结果") from exc
    refund, order, payment = _lock_refund(db, args[1])
    if refund.status != "processing":
        return refund
    validate_refund_result(result, refund, order, payment)
    refund.provider_refund_no = result.provider_refund_no
    if result.status == "success":
        return _settle_refund_success(db, refund, result.provider_refund_no)
    if result.status == "failed":
        _fail_refund(db, order, refund)
    db.commit()
    return refund


def review_refund(db, settings, admin, refund_no, decision, note="", benefit_units=None):
    refund, order, payment = _lock_refund(db, refund_no)
    if refund.status not in {"requested", "failed"}:
        raise ApiError(409, 40901, "退款单已处理")
    if decision == "reject":
        refund.status = "rejected"
        refund.reviewer_id = admin.id
        refund.review_note = note
        refund.reviewed_at = utcnow()
        db.commit()
        return refund
    if (
        not payment
        or payment.status != "paid"
        or refund.amount_cents > order.amount_cents - order.refunded_cents
        or db.scalar(
            select(CommerceRefund.id).where(
                CommerceRefund.order_id == order.id,
                CommerceRefund.id != refund.id,
                CommerceRefund.status.in_(["requested", "approved", "processing"]),
            )
        )
    ):
        raise ApiError(409, 40901, "退款单与原订单或在途申请冲突")
    units = _confirm_units(db, order, refund.amount_cents, refund.benefit_units)
    if (
        refund.amount_cents < order.amount_cents - order.refunded_cents or benefit_units is not None
    ) and benefit_units != units:
        raise ApiError(409, 40901, "审核权益与用户申请不一致，请重新核对")
    refund.benefit_units = units
    if order.product_snapshot["kind"] == "membership" and units:
        buyer = lock_buyer(db, order.user_id)
        if not _owns_membership_term(db, order, buyer, utcnow()):
            raise ApiError(409, 40901, "无法确认原订单会员期限，请人工核对后处理退款")
    refund.reviewer_id = admin.id
    refund.review_note = note
    refund.reviewed_at = utcnow()
    if payment is not None and payment.provider in REAL_PROVIDERS:
        return _request_online_refund(db, settings, refund, payment, order)
    if payment is not None and payment.provider != "sandbox":
        raise ApiError(409, 40901, "人工订单退款请走线下退款流程")
    refund.status = "processing"
    db.flush()
    _settle_refund_success(db, refund, "SBXRF" + refund.refund_no)
    return refund


def sync_refund(db, settings, admin, refund_no):
    """查询处理中或失败的退款，渠道确认成功后才收回权益。"""
    refund, order, payment = _lock_refund(db, refund_no)
    if refund.status not in {"processing", "failed"} or not refund.reviewer_id:
        raise ApiError(409, 40901, "退款单当前状态无需同步")
    if payment is None or payment.provider not in REAL_PROVIDERS:
        raise ApiError(409, 40901, "该退款单不是在线渠道退款")
    result = _query_refund(
        payment_adapters.adapter_for(settings, payment.provider), refund, order, payment
    )
    if result.status == "success":
        return _settle_refund_success(db, refund, result.provider_refund_no)
    if result.status == "failed":
        _fail_refund(db, order, refund)
        db.commit()
    return refund


def refund_payload(row, db=None):
    order = db.get(CommerceOrder, row.order_id) if db is not None else None
    bucket = (
        _original_bucket(db, order) if order and order.product_snapshot["kind"] == "token" else None
    )
    return _refund_payload(row, order, _credit_terms(bucket, utcnow()))


def _refund_payload(row, order, credit):
    return {
        "refund_no": row.refund_no,
        "credit": credit,
        "benefit_units": row.benefit_units,
        "membership_review_required": row.membership_review_required,
        "held_units": row.held_units,
        "benefit_kind": order.product_snapshot["kind"] if order else None,
        "order_no": order.order_no if order else None,
        "amount_cents": row.amount_cents,
        "status": row.status,
        "reason": row.reason,
        "review_note": row.review_note,
        "provider_refund_no": row.provider_refund_no,
        "reviewed_at": iso(row.reviewed_at),
        "created_at": iso(row.created_at),
        "completed_at": iso(row.completed_at),
    }


def admin_orders(db, limit=100):
    rows = db.scalars(select(CommerceOrder).order_by(CommerceOrder.id.desc()).limit(limit)).all()
    return [order_payload(row, include_payments=True, db=db) for row in rows]


def admin_refunds(db, limit=100):
    rows = db.execute(_refunds_with_credit().order_by(CommerceRefund.id.desc()).limit(limit))
    now = utcnow()
    return [_refund_payload(row, order, _credit_terms(bucket, now)) for row, order, bucket in rows]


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
