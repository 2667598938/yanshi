"""商业化接口输入模型。"""

from typing import Literal

from pydantic import Field

from .account import Strict


class CreateOrderInput(Strict):
    sku: str = Field(min_length=1, max_length=48)
    idempotency_key: str = Field(min_length=8, max_length=64)


class StartPaymentInput(Strict):
    provider: Literal["sandbox", "wechat", "alipay"] = "sandbox"


class RefundRequestInput(Strict):
    order_no: str = Field(min_length=1, max_length=32)
    reason: str = Field(min_length=2, max_length=300)
    amount_cents: int | None = Field(default=None, ge=1)


class ProductInput(Strict):
    sku: str = Field(min_length=2, max_length=48)
    kind: Literal["membership", "token"]
    title: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=500)
    price_cents: int = Field(ge=0, le=100_000_000)
    currency: Literal["CNY"] = "CNY"
    days: int = Field(default=0, ge=0, le=3650)
    token_units: int = Field(default=0, ge=0, le=10_000_000)
    token_valid_days: int = Field(default=365, ge=1, le=3650)
    active: bool = True
    sort_order: int = Field(default=0, ge=-1000, le=1000)


class ProductPatchInput(Strict):
    title: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    price_cents: int | None = Field(default=None, ge=0, le=100_000_000)
    days: int | None = Field(default=None, ge=0, le=3650)
    token_units: int | None = Field(default=None, ge=0, le=10_000_000)
    token_valid_days: int | None = Field(default=None, ge=1, le=3650)
    active: bool | None = None
    sort_order: int | None = Field(default=None, ge=-1000, le=1000)


class RefundReviewInput(Strict):
    decision: Literal["approve", "reject"]
    note: str = Field(default="", max_length=300)


class CommerceConfigInput(Strict):
    payment_mode: Literal["disabled", "sandbox", "wechat", "alipay"]
