"""营销活动、领取与事件输入模型。"""

from datetime import datetime
from typing import Literal

from pydantic import Field

from .account import Strict

ActivityType = Literal[
    "new_user",
    "vip_trial",
    "membership_discount",
    "renewal_discount",
    "plan_promo",
    "token_gift",
    "token_discount",
    "checkin",
    "streak",
    "focus_minutes",
    "task_reward",
    "countdown",
    "referral",
    "targeted",
    "batch_vip",
    "festival",
    "coupon",
    "redeem_code",
    "custom",
]
RewardType = Literal["membership_days", "vip_trial", "token_units", "coupon", "feature", "manual"]


class CampaignInput(Strict):
    send_inbox: bool = Field(default=True, strict=True)
    code: str = Field(min_length=3, max_length=48, pattern=r"^[a-z0-9_-]+$")
    activity_type: ActivityType = "custom"
    title: str = Field(min_length=1, max_length=100)
    subtitle: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=5000)
    cover_key: str = Field(default="", max_length=255)
    banner_key: str = Field(default="", max_length=255)
    icon: str = Field(default="", max_length=80)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    audience: Literal["all", "user", "vip", "new_user", "segment"] = "all"
    audience_value: list[int | str] = Field(default_factory=list)
    total_quota: int = Field(default=0, ge=0, le=2_000_000_000)
    per_user_limit: int = Field(default=1, ge=1, le=1000)
    budget_cents: int = Field(default=0, ge=0, le=2_000_000_000)
    unit_cost_cents: int = Field(default=0, ge=0, le=2_000_000_000)
    reward_type: RewardType = "manual"
    reward_value: dict = Field(default_factory=dict)
    reward_valid_days: int = Field(default=30, ge=0, le=3650)
    auto_approve: bool = False
    stackable: bool = False
    priority: int = Field(default=0, ge=-1000, le=1000)
    placements: list[Literal["activity", "home", "vip", "me", "all"]] = Field(default_factory=list)
    cta_label: str = Field(default="立即参与", max_length=40)
    cta_url: str = Field(default="/activities", max_length=200)
    config: dict = Field(default_factory=dict)


class CampaignPatch(Strict):
    send_inbox: bool | None = Field(default=None, strict=True)
    expected_version: int | None = Field(default=None, ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=100)
    subtitle: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    cover_key: str | None = Field(default=None, max_length=255)
    banner_key: str | None = Field(default=None, max_length=255)
    icon: str | None = Field(default=None, max_length=80)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    audience: Literal["all", "user", "vip", "new_user", "segment"] | None = None
    audience_value: list[int | str] | None = None
    total_quota: int | None = Field(default=None, ge=0, le=2_000_000_000)
    per_user_limit: int | None = Field(default=None, ge=1, le=1000)
    budget_cents: int | None = Field(default=None, ge=0, le=2_000_000_000)
    unit_cost_cents: int | None = Field(default=None, ge=0, le=2_000_000_000)
    reward_type: RewardType | None = None
    reward_value: dict | None = None
    reward_valid_days: int | None = Field(default=None, ge=0, le=3650)
    auto_approve: bool | None = None
    stackable: bool | None = None
    priority: int | None = Field(default=None, ge=-1000, le=1000)
    placements: list[Literal["activity", "home", "vip", "me", "all"]] | None = None
    cta_label: str | None = Field(default=None, max_length=40)
    cta_url: str | None = Field(default=None, max_length=200)
    config: dict | None = None
    status: Literal["draft", "published", "paused", "ended", "archived"] | None = None


class ClaimInput(Strict):
    expected_version: int | None = Field(default=None, ge=1, strict=True)
    idempotency_key: str = Field(min_length=8, max_length=64)


class EventInput(Strict):
    kind: Literal["exposure", "click"]
    event_key: str = Field(default="", max_length=64)


class ClaimReviewInput(Strict):
    decision: Literal["approve", "reject"]
    note: str = Field(default="", max_length=500)
