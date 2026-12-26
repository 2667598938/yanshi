"""P5 收费集中口径：定价、免费额度、高级容量、历史永久 VIP 处理。

单一事实源：定价默认值、AI 免费额度、房间免费容量档位都只在这里与
Settings 里定义一次，其他模块只引用，不各自硬编码。

- 定价默认值：月 19 / 季 49 / 年 149 元。标注“默认定价，用户可改”：
  可通过环境变量 VIP_PRICE_MONTHLY / VIP_PRICE_QUARTERLY /
  VIP_PRICE_YEARLY 改，不接真实支付网关。
- 付费开通仍保留管理员发放/邀请码核销；在线订单走 commerce.py 的
  支付模式开关，真实收款默认关闭。任何超额都只明确提示，不静默扣费。
- 历史永久 VIP 处理口径（P5 定稿，不静默改成永久，也不静默收回）：
  2026-11-29 之前已发放的 vip_permanent 账号继续有效，但标记为
  legacy_permanent / needs_confirmation（待管理员确认），管理员须在
  /api/v1/admin/vip/legacy 清单里逐个按月/季/年转为有到期时间的 VIP；
  新发永久已停售（admin.py 的 permanent 动作返回 400）；兑换码核销与
  管理员 grant/renew 会把 legacy 永久转为有到期时间的 VIP。
  is_vip() 仍把 legacy 永久判为 VIP——这是显式的过渡态，不是永久续卖。
- AI 额度分三档（见 ai_effective_limit）：VIP 包月用户在有效期内不限量
  （ai_vip_daily_limit=0 表示不限量）；审批授权用户沿用 ai_daily_limit；
  其他用户每天免费 ai_free_daily_limit 次（默认 5 次）。
- 自习室免费容量：文字房 20/50 人、音视频房 6 人；超出即高级功能。
"""

from app.modules.operations.services.features import has_feature
from app.modules.operations.services.features import is_vip as _is_vip

# 默认定价（元）。“默认定价，用户可改”——见 Settings 的同名字段。
VIP_PLANS_DEFAULT = {
    "monthly": {"key": "monthly", "label": "月卡", "days": 30, "price_cny": 19},
    "quarterly": {"key": "quarterly", "label": "季卡", "days": 90, "price_cny": 49},
    "yearly": {"key": "yearly", "label": "年卡", "days": 365, "price_cny": 149},
}
PRICING_NOTE = (
    "默认定价，用户可改：月 19 元 / 季 49 元 / 年 149 元；"
    "在线购买由后台支付模式控制，关闭时走兑换码或管理员发放，不会静默扣费。"
)

# 房间免费容量档位（超出即 VIP 高级功能）。
ROOM_FREE_CAPACITY = {"text_room": 50, "av_room": 6}

LEGACY_PERMANENT_NOTE = (
    "历史永久 VIP（P5 前发放），待管理员确认并按月/季/年转为有到期时间的 VIP；新发永久已停售。"
)


def vip_plans(settings=None):
    """返回月/季/年三档；价格优先取 Settings（环境变量可改），否则用默认值。"""
    plans = []
    for key, default in VIP_PLANS_DEFAULT.items():
        price = default["price_cny"]
        if settings is not None:
            override = getattr(settings, f"vip_price_{key}", None)
            if override is not None:
                price = override
        plans.append({**default, "price_cny": price, "note": PRICING_NOTE})
    return plans


def plan_for_days(days):
    for plan in VIP_PLANS_DEFAULT.values():
        if plan["days"] == days:
            return plan
    return None


def is_legacy_permanent(user):
    return bool(user is not None and getattr(user, "vip_permanent", False))


def is_vip(user):
    return _is_vip(user)


def ai_effective_limit(settings, db, user):
    """返回 (limit, quota_kind)：limit 为 None 表示 VIP 不限量。

    三档：VIP -> ai_vip_daily_limit（0=不限量）；审批授权 ai -> ai_daily_limit；
    其余 -> ai_free_daily_limit（默认每天 5 次）。
    """
    if _is_vip(user):
        vip_limit = getattr(settings, "ai_vip_daily_limit", 0)
        return (None, "vip") if not vip_limit else (vip_limit, "vip")
    if db is not None and has_feature(db, user, "ai"):
        return settings.ai_daily_limit, "granted"
    return getattr(settings, "ai_free_daily_limit", 5), "free"


def room_free_capacity(room_type):
    return ROOM_FREE_CAPACITY.get(room_type, 50)


def room_capacity_requires_vip(room_type, capacity):
    return capacity is not None and capacity > room_free_capacity(room_type)
