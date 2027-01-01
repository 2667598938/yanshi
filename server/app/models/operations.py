"""运营联系方式与人工购买订单。

人工交易与在线支付共享商品快照，但不共享支付流水：人工订单只有管理员确认
实际收款后才履约，绝不能凭用户上传的付款截图自动确认。赠送订单金额固定为 0，
不计入营业收入。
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


CONTACT_CHANNELS = (
    "wechat",
    "wechat_qr",
    "qq",
    "qq_qr",
    "email",
    "phone",
    "group",
    "group_qr",
    "official_account",
    "work_wechat",
    "custom",
)


class OperationContact(Base):
    """后台可排序、定时、分人群展示的官方联系方式。"""

    __tablename__ = "operation_contacts"
    __table_args__ = (
        CheckConstraint(
            "channel IN ('wechat','wechat_qr','qq','qq_qr','email','phone','group',"
            "'group_qr','official_account','work_wechat','custom')",
            name="ck_operation_contact_channel",
        ),
        CheckConstraint("audience IN ('all', 'user', 'vip')", name="ck_operation_contact_audience"),
        CheckConstraint("version >= 1", name="ck_operation_contact_version"),
    )

    id = Column(Integer, primary_key=True)
    name = Column(String(80), nullable=False)
    category = Column(
        String(32), nullable=False, default="official_customer", server_default="official_customer"
    )
    channel = Column(String(24), nullable=False)
    account = Column(String(200), nullable=False, default="", server_default="")
    contact_name = Column(String(80), nullable=False, default="", server_default="")
    icon = Column(String(80), nullable=False, default="", server_default="")
    qr_key = Column(String(255), nullable=False, default="", server_default="")
    note = Column(String(500), nullable=False, default="", server_default="")
    service_hours = Column(String(120), nullable=False, default="", server_default="")
    sort_order = Column(Integer, nullable=False, default=0, server_default="0")
    active = Column(Integer, nullable=False, default=1, server_default="1")
    placements = Column(JSON, nullable=False, default=list)
    audience = Column(String(8), nullable=False, default="all", server_default="all")
    starts_at = Column(DateTime, nullable=True)
    ends_at = Column(DateTime, nullable=True)
    version = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime, default=now, nullable=False)
    updated_at = Column(DateTime, default=now, nullable=False)


class CommerceManualOrder(Base):
    """人工购买申请；付款凭证只是待审材料，不是收款事实。"""

    __tablename__ = "commerce_manual_orders"
    __table_args__ = (
        UniqueConstraint("order_no", name="uq_commerce_manual_order_no"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_commerce_manual_order_idem"),
        CheckConstraint(
            "status IN ('awaiting_contact','awaiting_payment','awaiting_review','confirmed',"
            "'fulfilled','rejected','cancelled','closed','refunding','refunded')",
            name="ck_commerce_manual_order_status",
        ),
        CheckConstraint("source IN ('manual', 'gift')", name="ck_commerce_manual_order_source"),
        CheckConstraint("amount_cents >= 0", name="ck_commerce_manual_order_amount"),
        CheckConstraint("discount_cents >= 0", name="ck_commerce_manual_order_discount"),
    )

    id = Column(Integer, primary_key=True)
    order_no = Column(String(32), nullable=False, index=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    product_id = Column(ForeignKey("commerce_products.id"), nullable=False, index=True)
    product_snapshot = Column(JSON, nullable=False)
    amount_cents = Column(Integer, nullable=False)
    currency = Column(String(3), nullable=False, default="CNY", server_default="CNY")
    status = Column(
        String(24), nullable=False, default="awaiting_contact", server_default="awaiting_contact"
    )
    source = Column(String(8), nullable=False, default="manual", server_default="manual")
    idempotency_key = Column(String(64), nullable=True)
    coupon_id = Column(
        ForeignKey("marketing_coupons.id", name="fk_manual_order_coupon"), nullable=True
    )
    coupon_code = Column(String(32), nullable=False, default="", server_default="")
    discount_cents = Column(Integer, nullable=False, default=0, server_default="0")
    contact_snapshot = Column(JSON, nullable=False, default=list)
    buyer_note = Column(String(500), nullable=False, default="", server_default="")
    proof_keys = Column(JSON, nullable=False, default=list)
    proof_note = Column(String(500), nullable=False, default="", server_default="")
    reviewer_id = Column(ForeignKey("users.id"), nullable=True)
    review_note = Column(String(500), nullable=False, default="", server_default="")
    confirmed_at = Column(DateTime, nullable=True)
    fulfilled_at = Column(DateTime, nullable=True)
    cancelled_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=now, nullable=False, index=True)
    updated_at = Column(DateTime, default=now, nullable=False, onupdate=now)


class CommerceManualLedger(Base):
    """人工交易与赠送的独立流水；不与在线支付流水混记。"""

    __tablename__ = "commerce_manual_ledger"
    __table_args__ = (
        CheckConstraint(
            "account IN ('cash', 'membership', 'token')", name="ck_commerce_manual_ledger_account"
        ),
        CheckConstraint(
            "direction IN ('debit', 'credit')", name="ck_commerce_manual_ledger_direction"
        ),
    )

    id = Column(Integer, primary_key=True)
    order_id = Column(ForeignKey("commerce_manual_orders.id"), nullable=False, index=True)
    account = Column(String(16), nullable=False)
    direction = Column(String(8), nullable=False)
    amount_cents = Column(Integer, nullable=False, default=0, server_default="0")
    units = Column(BigInteger(), nullable=False, default=0, server_default="0")
    memo = Column(String(300), nullable=False, default="", server_default="")
    created_at = Column(DateTime, default=now, nullable=False, index=True)


class ManualCashReceipt(Base):
    """Confirmed funds are held separately from revenue until fulfillment."""

    __tablename__ = "commerce_manual_cash_receipts"
    __table_args__ = (
        CheckConstraint("amount_cents > 0", name="ck_manual_receipt_positive"),
        UniqueConstraint("payment_reference", name="uq_manual_receipt_payment"),
        UniqueConstraint("refund_reference", name="uq_manual_receipt_refund"),
    )

    order_id = Column(
        ForeignKey("commerce_manual_orders.id"), primary_key=True, autoincrement=False
    )
    user_id = Column(ForeignKey("users.id"), nullable=False)
    confirmed_by = Column(ForeignKey("users.id"), nullable=False)
    confirmed_at = Column(DateTime, nullable=False)
    amount_cents = Column(Integer, nullable=False)
    currency = Column(String(3), nullable=False)
    payment_channel = Column(String(16), nullable=False)
    payment_reference = Column(String(80), nullable=False)
    refund_reference = Column(String(80))
    refunded_at = Column(DateTime)
    refunded_by = Column(ForeignKey("users.id"))
    refund_note = Column(String(500))
