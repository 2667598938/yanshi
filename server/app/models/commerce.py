"""会员与 Token 商品的订单、支付、履约、退款及财务流水。

支付渠道凭证未配置时只允许 sandbox 适配器；真实微信/支付宝交易默认关闭。
订单金额、商品快照、履约结果均以本表为唯一事实源，钱包余额由
AIWalletBucket 账本承担，不能直接改余额。
"""

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)

from ..database import Base
from ..time import utcnow


def now():
    return utcnow()


class CommerceProduct(Base):
    __tablename__ = "commerce_products"
    __table_args__ = (
        UniqueConstraint("sku", name="uq_commerce_product_sku"),
        CheckConstraint("kind IN ('membership', 'token')", name="ck_commerce_product_kind"),
        CheckConstraint("price_cents >= 0", name="ck_commerce_product_price"),
        CheckConstraint("version >= 1", name="ck_commerce_product_version"),
        CheckConstraint("original_price_cents >= 0", name="ck_commerce_product_original_price"),
        CheckConstraint(
            "audience IN ('all', 'new_user', 'existing_user')",
            name="ck_commerce_product_audience",
        ),
    )

    id = Column(Integer, primary_key=True)
    sku = Column(String(48), nullable=False)
    kind = Column(String(16), nullable=False)
    title = Column(String(80), nullable=False)
    description = Column(String(500), nullable=False, default="", server_default="")
    price_cents = Column(Integer, nullable=False)
    original_price_cents = Column(Integer, nullable=False, default=0, server_default="0")
    currency = Column(String(3), nullable=False, default="CNY", server_default="CNY")
    level = Column(String(24), nullable=False, default="vip", server_default="vip")
    badge = Column(String(40), nullable=False, default="", server_default="")
    perks = Column(JSON, nullable=False, default=list)
    featured = Column(Integer, nullable=False, default=0, server_default="0")
    purchase_limit_per_user = Column(Integer, nullable=False, default=0, server_default="0")
    audience = Column(String(16), nullable=False, default="all", server_default="all")
    days = Column(Integer, nullable=False, default=0, server_default="0")
    token_units = Column(BigInteger, nullable=False, default=0, server_default="0")
    token_valid_days = Column(Integer, nullable=False, default=365, server_default="365")
    active = Column(Integer, nullable=False, default=1, server_default="1")
    sort_order = Column(Integer, nullable=False, default=0, server_default="0")
    version = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime, default=now, nullable=False)
    updated_at = Column(DateTime, default=now, nullable=False)


class CommerceOrder(Base):
    __tablename__ = "commerce_orders"
    __table_args__ = (
        UniqueConstraint("order_no", name="uq_commerce_order_no"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_commerce_order_idem"),
        CheckConstraint(
            "status IN ('pending', 'paid', 'fulfilled', 'closed', 'refunded', 'partially_refunded')",
            name="ck_commerce_order_status",
        ),
        CheckConstraint(
            "payment_status IN ('pending', 'processing', 'paid', 'failed', 'closed')",
            name="ck_commerce_order_payment_status",
        ),
        CheckConstraint(
            "fulfillment_status IN ('none', 'pending', 'done', 'failed')",
            name="ck_commerce_order_fulfillment_status",
        ),
        CheckConstraint("amount_cents >= 0", name="ck_commerce_order_amount"),
        CheckConstraint("discount_cents >= 0", name="ck_commerce_order_discount"),
    )

    id = Column(Integer, primary_key=True)
    order_no = Column(String(32), nullable=False, index=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    product_id = Column(ForeignKey("commerce_products.id"), nullable=False, index=True)
    product_snapshot = Column(JSON, nullable=False)
    amount_cents = Column(Integer, nullable=False)
    currency = Column(String(3), nullable=False, default="CNY", server_default="CNY")
    status = Column(String(24), nullable=False, default="pending", server_default="pending")
    payment_status = Column(String(16), nullable=False, default="pending", server_default="pending")
    fulfillment_status = Column(String(16), nullable=False, default="none", server_default="none")
    idempotency_key = Column(String(64), nullable=True)
    coupon_id = Column(
        ForeignKey("marketing_coupons.id", name="fk_commerce_order_coupon"), nullable=True
    )
    coupon_code = Column(String(32), nullable=False, default="", server_default="")
    discount_cents = Column(Integer, nullable=False, default=0, server_default="0")
    paid_at = Column(DateTime)
    fulfilled_at = Column(DateTime)
    closed_at = Column(DateTime)
    refunded_cents = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime, default=now, nullable=False, index=True)
    updated_at = Column(DateTime, default=now, nullable=False, onupdate=now)


class CommercePayment(Base):
    __tablename__ = "commerce_payments"
    __table_args__ = (
        UniqueConstraint("provider", "provider_trade_no", name="uq_commerce_payment_trade"),
        CheckConstraint("amount_cents >= 0", name="ck_commerce_payment_amount"),
        CheckConstraint(
            "status IN ('created', 'pending', 'paid', 'failed', 'closed', 'refunded')",
            name="ck_commerce_payment_status",
        ),
    )

    id = Column(Integer, primary_key=True)
    order_id = Column(ForeignKey("commerce_orders.id"), nullable=False, index=True)
    provider = Column(String(24), nullable=False)
    provider_trade_no = Column(String(80), nullable=False)
    amount_cents = Column(Integer, nullable=False)
    currency = Column(String(3), nullable=False, default="CNY", server_default="CNY")
    status = Column(String(16), nullable=False, default="created", server_default="created")
    payment_url = Column(String(1000), nullable=False, default="", server_default="")
    request_payload = Column(JSON, nullable=False, default=dict)
    callback_payload = Column(JSON, nullable=True)
    verified_at = Column(DateTime)
    created_at = Column(DateTime, default=now, nullable=False)
    updated_at = Column(DateTime, default=now, nullable=False, onupdate=now)


class CommercePaymentEvent(Base):
    __tablename__ = "commerce_payment_events"
    __table_args__ = (UniqueConstraint("provider", "event_id", name="uq_commerce_payment_event"),)

    id = Column(Integer, primary_key=True)
    provider = Column(String(24), nullable=False)
    event_id = Column(String(120), nullable=False)
    order_id = Column(ForeignKey("commerce_orders.id"), nullable=False, index=True)
    payload = Column(JSON, nullable=False)
    processed_at = Column(DateTime, default=now, nullable=False)


class CommerceRefund(Base):
    __tablename__ = "commerce_refunds"
    __table_args__ = (
        UniqueConstraint("refund_no", name="uq_commerce_refund_no"),
        CheckConstraint("amount_cents >= 0", name="ck_commerce_refund_amount"),
        CheckConstraint(
            "status IN ('requested', 'approved', 'processing', 'success', 'failed', 'rejected')",
            name="ck_commerce_refund_status",
        ),
    )

    id = Column(Integer, primary_key=True)
    refund_no = Column(String(32), nullable=False, index=True)
    order_id = Column(ForeignKey("commerce_orders.id"), nullable=False, index=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    amount_cents = Column(Integer, nullable=False)
    reason = Column(String(300), nullable=False)
    status = Column(String(16), nullable=False, default="requested", server_default="requested")
    reviewer_id = Column(ForeignKey("users.id"), nullable=True)
    provider_refund_no = Column(String(80), nullable=True)
    benefit_units = Column(BigInteger)
    held_units = Column(BigInteger, nullable=False, default=0, server_default="0")
    review_note = Column(String(300), nullable=False, default="", server_default="")
    created_at = Column(DateTime, default=now, nullable=False)
    reviewed_at = Column(DateTime)
    completed_at = Column(DateTime)
    updated_at = Column(DateTime, default=now, nullable=False, onupdate=now)


class CommerceLedger(Base):
    """财务流水：金额与额度分列，禁止把未知金额写成 0。"""

    __tablename__ = "commerce_ledger"
    __table_args__ = (
        CheckConstraint(
            "account IN ('cash', 'membership', 'token')",
            name="ck_commerce_ledger_account",
        ),
        CheckConstraint("direction IN ('debit', 'credit')", name="ck_commerce_ledger_direction"),
    )

    id = Column(Integer, primary_key=True)
    order_id = Column(ForeignKey("commerce_orders.id"), nullable=False, index=True)
    refund_id = Column(ForeignKey("commerce_refunds.id"), nullable=True, index=True)
    account = Column(String(16), nullable=False)
    direction = Column(String(8), nullable=False)
    amount_cents = Column(Integer, nullable=False, default=0, server_default="0")
    units = Column(BigInteger, nullable=False, default=0, server_default="0")
    memo = Column(String(300), nullable=False, default="", server_default="")
    created_at = Column(DateTime, default=now, nullable=False, index=True)


class MembershipTerm(Base):
    __tablename__ = "membership_terms"
    __table_args__ = (CheckConstraint("ends_at > starts_at", name="ck_membership_term_dates"),)
    source = Column(String(12), primary_key=True)
    order_no = Column(String(64), primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    starts_at = Column(DateTime, nullable=False)
    ends_at = Column(DateTime, nullable=False)
    reversed_at = Column(DateTime)
    superseded_at = Column(DateTime)
    anchor_day = Column(Integer)


class CommerceCheck(Base):
    """按本地流水创建日记录签名查询结果，绝不回写金额。"""

    __tablename__ = "commerce_checks"
    subject = Column(String(40), primary_key=True)
    day = Column(String(10), nullable=False, index=True)
    provider = Column(String(16), nullable=False)
    order_no = Column(String(32), nullable=False)
    refund_no = Column(String(32), nullable=False)
    status = Column(String(24), nullable=False)
    snapshot = Column(JSON, nullable=False)
    lease = Column(String(32))
    checked_at = Column(DateTime, nullable=False)
    reviewer_id = Column(ForeignKey("users.id"))
    note = Column(String(300))
    reviewed_at = Column(DateTime)
    bill_id = Column(ForeignKey("commerce_bills.id", name="fk_check_bill"), index=True)


class CommerceBill(Base):
    """商户日账单快照，不保存文件、买家标识或商品描述。"""

    __tablename__ = "commerce_bills"
    id = Column(Integer, primary_key=True)
    digest = Column(String(64), nullable=False, unique=True)
    provider = Column(String(16), nullable=False)
    day = Column(String(10), nullable=False, index=True)
    actor_id = Column(ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=now, nullable=False)
    summary = Column(JSON, nullable=False)
