"""运营联系方式与人工订单输入模型。"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from .account import AdminMemberUpdate, Strict
from .commerce import CreateOrderInput


class ContactInput(Strict):
    name: str = Field(min_length=1, max_length=80)
    category: Literal["official_customer", "business", "technical", "community"] = (
        "official_customer"
    )
    channel: Literal[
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
    ]
    account: str = Field(default="", max_length=200)
    contact_name: str = Field(default="", max_length=80)
    icon: str = Field(default="", max_length=80)
    qr_key: str = Field(default="", max_length=255)
    note: str = Field(default="", max_length=500)
    service_hours: str = Field(default="", max_length=120)
    sort_order: int = Field(default=0, ge=-1000, le=1000)
    active: bool = True
    placements: list[Literal["vip", "token", "support", "me", "activity", "all"]] = Field(
        default_factory=list
    )
    audience: Literal["all", "user", "vip"] = "all"
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class ContactPatch(Strict):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    category: Literal["official_customer", "business", "technical", "community"] | None = None
    channel: (
        Literal[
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
        ]
        | None
    ) = None
    account: str | None = Field(default=None, max_length=200)
    contact_name: str | None = Field(default=None, max_length=80)
    icon: str | None = Field(default=None, max_length=80)
    qr_key: str | None = Field(default=None, max_length=255)
    note: str | None = Field(default=None, max_length=500)
    service_hours: str | None = Field(default=None, max_length=120)
    sort_order: int | None = Field(default=None, ge=-1000, le=1000)
    active: bool | None = None
    placements: list[Literal["vip", "token", "support", "me", "activity", "all"]] | None = None
    audience: Literal["all", "user", "vip"] | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class ManualOrderInput(CreateOrderInput):
    note: str = Field(default="", max_length=500)


class ManualProofInput(Strict):
    proof_keys: list[str] = Field(min_length=1, max_length=6)
    note: str = Field(default="", max_length=500)


class ManualTransitionInput(Strict):
    action: Literal["confirm", "fulfill", "reject", "close", "refund"]
    note: str = Field(default="", max_length=500)


class ManualGiftInput(Strict):
    expected_version: int | None = Field(default=None, ge=1, strict=True)
    user_id: int = Field(ge=1)
    sku: str = Field(min_length=1, max_length=48)
    note: str = Field(default="管理员赠送", max_length=500)


class MemberChange(AdminMemberUpdate):
    request_id: UUID | None = None
    expected_vip_until: datetime | None = None
    expected_vip_permanent: bool | None = Field(default=None, strict=True)
