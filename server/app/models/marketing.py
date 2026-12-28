"""营销活动、领取记录、事件与优惠券。所有规则由受控配置驱动，不执行脚本。"""

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from ..database import Base
from ..time import utcnow


def now():
    return utcnow()


class MarketingCampaign(Base):
    __tablename__ = "marketing_campaigns"
    __table_args__ = (
        UniqueConstraint("code", name="uq_marketing_campaign_code"),
        CheckConstraint(
            "status IN ('draft','published','paused','ended','archived')",
            name="ck_marketing_campaign_status",
        ),
        CheckConstraint(
            "audience IN ('all','user','vip','new_user','segment')",
            name="ck_marketing_campaign_audience",
        ),
        CheckConstraint(
            "reward_type IN ('membership_days','vip_trial','token_units','coupon','feature','manual')",
            name="ck_marketing_campaign_reward",
        ),
        CheckConstraint("total_quota >= 0", name="ck_marketing_campaign_quota"),
        CheckConstraint("per_user_limit >= 1", name="ck_marketing_campaign_user_limit"),
        CheckConstraint("budget_cents >= 0", name="ck_marketing_campaign_budget"),
        CheckConstraint("unit_cost_cents >= 0", name="ck_marketing_campaign_unit_cost"),
        CheckConstraint("version >= 1", name="ck_marketing_campaign_version"),
    )

    id = Column(Integer, primary_key=True)
    code = Column(String(48), nullable=False, index=True)
    activity_type = Column(String(32), nullable=False, default="custom", server_default="custom")
    title = Column(String(100), nullable=False)
    subtitle = Column(String(200), nullable=False, default="", server_default="")
    description = Column(Text, nullable=False, default="", server_default="")
    cover_key = Column(String(255), nullable=False, default="", server_default="")
    banner_key = Column(String(255), nullable=False, default="", server_default="")
    icon = Column(String(80), nullable=False, default="", server_default="")
    status = Column(String(16), nullable=False, default="draft", server_default="draft", index=True)
    inbox_state = Column(String(12), nullable=False, default="pending", server_default="pending")
    starts_at = Column(DateTime, nullable=True)
    ends_at = Column(DateTime, nullable=True)
    audience = Column(String(16), nullable=False, default="all", server_default="all")
    audience_value = Column(JSON, nullable=False, default=list)
    total_quota = Column(Integer, nullable=False, default=0, server_default="0")
    per_user_limit = Column(Integer, nullable=False, default=1, server_default="1")
    budget_cents = Column(Integer, nullable=False, default=0, server_default="0")
    unit_cost_cents = Column(Integer, nullable=False, default=0, server_default="0")
    reward_type = Column(String(24), nullable=False, default="manual", server_default="manual")
    reward_value = Column(JSON, nullable=False, default=dict)
    reward_valid_days = Column(Integer, nullable=False, default=30, server_default="30")
    auto_approve = Column(Integer, nullable=False, default=0, server_default="0")
    stackable = Column(Integer, nullable=False, default=0, server_default="0")
    priority = Column(Integer, nullable=False, default=0, server_default="0")
    placements = Column(JSON, nullable=False, default=list)
    cta_label = Column(String(40), nullable=False, default="立即参与", server_default="立即参与")
    cta_url = Column(
        String(200), nullable=False, default="/activities", server_default="/activities"
    )
    config = Column(JSON, nullable=False, default=dict)
    version = Column(Integer, nullable=False, default=1, server_default="1")
    created_by = Column(ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=now, nullable=False)
    updated_at = Column(DateTime, default=now, onupdate=now, nullable=False)


class MarketingClaim(Base):
    __tablename__ = "marketing_claims"
    __table_args__ = (
        UniqueConstraint("claim_no", name="uq_marketing_claim_no"),
        UniqueConstraint(
            "user_id", "campaign_id", "idempotency_key", name="uq_marketing_claim_idem"
        ),
        CheckConstraint(
            "status IN ('pending','granted','rejected','revoked')",
            name="ck_marketing_claim_status",
        ),
        CheckConstraint("cost_cents >= 0", name="ck_marketing_claim_cost"),
    )

    id = Column(Integer, primary_key=True)
    claim_no = Column(String(32), nullable=False, index=True)
    campaign_id = Column(ForeignKey("marketing_campaigns.id"), nullable=False, index=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    status = Column(
        String(16), nullable=False, default="pending", server_default="pending", index=True
    )
    idempotency_key = Column(String(64), nullable=False)
    reward_snapshot = Column(JSON, nullable=False, default=dict)
    cost_cents = Column(Integer, nullable=False, default=0, server_default="0")
    coupon_id = Column(ForeignKey("marketing_coupons.id"), nullable=True)
    note = Column(String(500), nullable=False, default="", server_default="")
    reviewed_by = Column(ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    granted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=now, nullable=False, index=True)


class MarketingEvent(Base):
    __tablename__ = "marketing_events"
    __table_args__ = (
        UniqueConstraint(
            "campaign_id", "user_id", "kind", "event_key", name="uq_marketing_event_once"
        ),
        CheckConstraint(
            "kind IN ('exposure','click','participate','reward')", name="ck_marketing_event_kind"
        ),
    )

    id = Column(Integer, primary_key=True)
    campaign_id = Column(ForeignKey("marketing_campaigns.id"), nullable=False, index=True)
    user_id = Column(ForeignKey("users.id"), nullable=True, index=True)
    kind = Column(String(16), nullable=False)
    event_key = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=now, nullable=False, index=True)


class MarketingCoupon(Base):
    __tablename__ = "marketing_coupons"
    __table_args__ = (
        UniqueConstraint("code", name="uq_marketing_coupon_code"),
        CheckConstraint(
            "status IN ('active','locked','used','revoked','expired')",
            name="ck_marketing_coupon_status",
        ),
        CheckConstraint(
            "kind IN ('membership_days','token_units','discount')", name="ck_marketing_coupon_kind"
        ),
    )

    id = Column(Integer, primary_key=True)
    campaign_id = Column(ForeignKey("marketing_campaigns.id"), nullable=True)
    user_id = Column(ForeignKey("users.id"), nullable=True, index=True)
    code = Column(String(32), nullable=False, index=True)
    kind = Column(
        String(24), nullable=False, default="membership_days", server_default="membership_days"
    )
    value = Column(JSON, nullable=False, default=dict)
    status = Column(
        String(16), nullable=False, default="active", server_default="active", index=True
    )
    expires_at = Column(DateTime, nullable=True)
    used_at = Column(DateTime, nullable=True)
    locked_at = Column(DateTime, nullable=True)
    locked_until = Column(DateTime, nullable=True)
    locked_ref = Column(String(32), nullable=True, index=True)
    created_at = Column(DateTime, default=now, nullable=False)
