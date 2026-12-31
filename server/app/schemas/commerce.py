"""商业化接口输入模型。"""

from typing import Literal

from pydantic import Field

from .account import Strict


class CheckoutQuoteInput(Strict):
    sku: str = Field(min_length=1, max_length=48)
    coupon_code: str = Field(default="", max_length=32)


class CheckoutConfirmation(Strict):
    payment_mode: Literal["manual", "sandbox", "wechat", "alipay"]
    product_id: int = Field(strict=True, ge=1)
    version: int = Field(strict=True, ge=1)
    price_cents: int = Field(strict=True, ge=0)
    discount_cents: int = Field(strict=True, ge=0)
    amount_cents: int = Field(strict=True, ge=0)
    coupon_code: str = Field(max_length=32)


class CreateOrderInput(CheckoutQuoteInput):
    idempotency_key: str = Field(min_length=8, max_length=64)
    confirmation: CheckoutConfirmation | None = None


class StartPaymentInput(Strict):
    provider: Literal["sandbox", "wechat", "alipay"] = "sandbox"


class RefundRequestInput(Strict):
    benefit_units: int | None = Field(default=None, ge=0, strict=True)
    order_no: str = Field(min_length=1, max_length=32)
    reason: str = Field(min_length=2, max_length=300)
    amount_cents: int | None = Field(default=None, ge=1, strict=True)


class ProductInput(Strict):
    sku: str = Field(min_length=2, max_length=48)
    kind: Literal["membership", "token"]
    title: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=500)
    price_cents: int = Field(ge=0, le=100_000_000)
    original_price_cents: int = Field(default=0, ge=0, le=100_000_000)
    level: str = Field(default="vip", max_length=24)
    badge: str = Field(default="", max_length=40)
    perks: list[str] = Field(default_factory=list, max_length=20)
    featured: bool = False
    purchase_limit_per_user: int = Field(default=0, ge=0, le=1000)
    audience: Literal["all", "new_user", "existing_user"] = "all"
    currency: Literal["CNY"] = "CNY"
    days: int = Field(default=0, ge=0, le=3650)
    token_units: int = Field(default=0, ge=0, le=10_000_000)
    token_valid_days: int = Field(
        default=365, ge=1, le=3650, description="仅限后台赠送额度的有效天数"
    )
    active: bool = True
    sort_order: int = Field(default=0, ge=-1000, le=1000)


class ProductPatchInput(Strict):
    expected_version: int | None = Field(default=None, ge=1, strict=True)
    title: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    price_cents: int | None = Field(default=None, ge=0, le=100_000_000)
    original_price_cents: int | None = Field(default=None, ge=0, le=100_000_000)
    level: str | None = Field(default=None, max_length=24)
    badge: str | None = Field(default=None, max_length=40)
    perks: list[str] | None = Field(default=None, max_length=20)
    featured: bool | None = None
    purchase_limit_per_user: int | None = Field(default=None, ge=0, le=1000)
    audience: Literal["all", "new_user", "existing_user"] | None = None
    days: int | None = Field(default=None, ge=0, le=3650)
    token_units: int | None = Field(default=None, ge=0, le=10_000_000)
    token_valid_days: int | None = Field(
        default=None, ge=1, le=3650, description="仅限后台赠送额度的有效天数"
    )
    active: bool | None = None
    sort_order: int | None = Field(default=None, ge=-1000, le=1000)


class RefundReviewInput(Strict):
    benefit_units: int | None = Field(default=None, ge=0, strict=True)
    decision: Literal["approve", "reject"]
    note: str = Field(default="", max_length=300)


class CommerceConfigInput(Strict):
    payment_mode: Literal["disabled", "manual", "sandbox", "wechat", "alipay"]


class CheckReviewInput(Strict):
    note: str = Field(min_length=1, max_length=300)


class MembershipResolution(Strict):
    order_no: str = Field(min_length=1, max_length=32)
    amount_cents: int = Field(strict=True, gt=0)
    decision: Literal["keep_membership"]
    note: str = Field(min_length=1, max_length=300)
