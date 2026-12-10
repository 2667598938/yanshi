"""用户分群规则校验与动态成员计算。"""

import re
from datetime import timedelta

from sqlalchemy import distinct, func, select

from ..errors import ApiError
from ..models import AIUsageDaily, CommerceManualOrder, SupportTicket, User
from ..models.ai import AIWalletBucket
from ..models.segments import UserSegment
from ..time import utcnow

CODE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
RULE_KEYS = {
    "vip",
    "registered_days_min",
    "registered_days_max",
    "last_seen_days_max",
    "ai_requests_min",
    "token_balance_min",
    "has_purchase",
    "has_support",
    "onboarding",
}
VIP_VALUES = {"active", "expired", "never"}
ONBOARDING_VALUES = {"done", "not_done"}


def _code(value):
    code = (value or "").strip().lower()
    if not CODE_RE.match(code):
        raise ApiError(400, 40001, "分群标识只能使用小写字母、数字、下划线和连字符")
    return code


def validate_rules(rules):
    if not isinstance(rules, dict):
        raise ApiError(400, 40002, "分群规则必须是对象")
    unknown = set(rules) - RULE_KEYS
    if unknown:
        raise ApiError(400, 40002, f"不支持的分群条件：{', '.join(sorted(unknown))}")
    clean = {}
    for key, value in rules.items():
        if key == "vip":
            if value not in VIP_VALUES:
                raise ApiError(400, 40002, "vip 条件无效")
        elif key in {"registered_days_min", "registered_days_max", "last_seen_days_max"}:
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 3650:
                raise ApiError(400, 40002, f"{key} 必须是 0-3650 的整数")
        elif key in {"ai_requests_min", "token_balance_min"}:
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ApiError(400, 40002, f"{key} 必须是非负整数")
        elif key in {"has_purchase", "has_support"}:
            if not isinstance(value, bool):
                raise ApiError(400, 40002, f"{key} 必须是布尔值")
        elif key == "onboarding" and value not in ONBOARDING_VALUES:
            raise ApiError(400, 40002, "onboarding 条件无效")
        clean[key] = value
    if (
        "registered_days_min" in clean
        and "registered_days_max" in clean
        and clean["registered_days_min"] > clean["registered_days_max"]
    ):
        raise ApiError(400, 40002, "注册天数下限不能大于上限")
    return clean


def _facts(db):
    now = utcnow()
    ai_requests = dict(
        db.execute(
            select(
                AIUsageDaily.user_id, func.coalesce(func.sum(AIUsageDaily.requests), 0)
            ).group_by(AIUsageDaily.user_id)
        ).all()
    )
    token_balance = dict(
        db.execute(
            select(
                AIWalletBucket.user_id,
                func.coalesce(func.sum(AIWalletBucket.available - AIWalletBucket.reserved), 0),
            )
            .where(AIWalletBucket.expires_at > now)
            .group_by(AIWalletBucket.user_id)
        ).all()
    )
    purchased = set(
        db.scalars(
            select(distinct(CommerceManualOrder.user_id)).where(
                CommerceManualOrder.status.in_(["confirmed", "fulfilled"])
            )
        ).all()
    )
    supported = set(db.scalars(select(distinct(SupportTicket.user_id))).all())
    return ai_requests, token_balance, purchased, supported


def _vip_state(user, now):
    if user.vip_permanent or (user.vip_until and user.vip_until > now):
        return "active"
    if user.vip_until and user.vip_until <= now:
        return "expired"
    return "never"


def _matches(user, rules, facts, now):
    ai_requests, token_balance, purchased, supported = facts
    age_days = (now - user.created_at).days if user.created_at else 0
    if "registered_days_min" in rules and age_days < rules["registered_days_min"]:
        return False
    if "registered_days_max" in rules and age_days > rules["registered_days_max"]:
        return False
    if "vip" in rules and _vip_state(user, now) != rules["vip"]:
        return False
    if "last_seen_days_max" in rules:
        if not user.last_seen_at:
            return False
        if user.last_seen_at < now - timedelta(days=rules["last_seen_days_max"]):
            return False
    if "ai_requests_min" in rules and int(ai_requests.get(user.id, 0)) < rules["ai_requests_min"]:
        return False
    if (
        "token_balance_min" in rules
        and int(token_balance.get(user.id, 0)) < rules["token_balance_min"]
    ):
        return False
    if rules.get("has_purchase") is True and user.id not in purchased:
        return False
    if rules.get("has_support") is True and user.id not in supported:
        return False
    if "onboarding" in rules:
        expected = "done" if rules["onboarding"] == "done" else "not_done"
        actual = "done" if user.onboarding_state == "done" else "not_done"
        if expected != actual:
            return False
    return True


def members_for_rules(db, rules, limit=10000):
    clean = validate_rules(rules)
    now = utcnow()
    facts = _facts(db)
    users = db.scalars(
        select(User)
        .where(User.status == "active", User.role == "member")
        .order_by(User.id)
        .limit(limit)
    ).all()
    return [user for user in users if _matches(user, clean, facts, now)]


def segment_payload(row, count=None):
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "description": row.description,
        "rules": dict(row.rules or {}),
        "enabled": bool(row.enabled),
        "version": row.version,
        "member_count": count,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def list_segments(db, *, include_disabled=False):
    rows = db.scalars(
        select(UserSegment).order_by(UserSegment.enabled.desc(), UserSegment.id.desc())
    ).all()
    if not include_disabled:
        rows = [row for row in rows if row.enabled]
    return [
        segment_payload(row, len(members_for_rules(db, row.rules or {})))
        if row.enabled
        else segment_payload(row, 0)
        for row in rows
    ]


def create_segment(db, body, actor_id, before_commit=None):
    code = _code(body.code)
    if db.scalar(select(UserSegment.id).where(UserSegment.code == code)):
        raise ApiError(409, 40901, "分群标识已存在")
    rules = validate_rules(body.rules)
    row = UserSegment(
        code=code,
        name=body.name.strip(),
        description=body.description.strip(),
        rules=rules,
        enabled=int(body.enabled),
        updated_by=actor_id,
    )
    db.add(row)
    db.flush()
    data = segment_payload(
        row, len(members_for_rules(db, rules) if row.enabled else 0) if row.enabled else 0
    )
    if before_commit:
        before_commit(data)
    db.commit()
    return data


def patch_segment(db, row, body, actor_id, before_commit=None):
    values = body.model_dump(exclude_none=True)
    if "code" in values:
        values["code"] = _code(values["code"])
        exists = db.scalar(
            select(UserSegment.id).where(
                UserSegment.code == values["code"], UserSegment.id != row.id
            )
        )
        if exists:
            raise ApiError(409, 40901, "分群标识已存在")
    if "rules" in values:
        values["rules"] = validate_rules(values["rules"])
    for key, value in values.items():
        setattr(row, key, value)
    row.version += 1
    row.updated_by = actor_id
    row.updated_at = utcnow()
    db.flush()
    count = len(members_for_rules(db, row.rules or {})) if row.enabled else 0
    data = segment_payload(row, count)
    if before_commit:
        before_commit(data)
    db.commit()
    return data


def disable_segment(db, row, actor_id, before_commit=None):
    row.enabled = 0
    row.version += 1
    row.updated_by = actor_id
    row.updated_at = utcnow()
    db.flush()
    data = segment_payload(row, 0)
    if before_commit:
        before_commit(data)
    db.commit()
    return data


def resolve_codes(db, codes):
    clean = []
    for value in codes or []:
        if isinstance(value, str) and value.strip():
            clean.append(value.strip().lower())
    if not clean:
        return set()
    rows = db.scalars(
        select(UserSegment).where(UserSegment.code.in_(clean), UserSegment.enabled.is_(True))
    ).all()
    found = set()
    for row in rows:
        found.update(user.id for user in members_for_rules(db, row.rules or {}))
    return found


def member_profiles(db, row, offset=0, limit=100):
    users = members_for_rules(db, row.rules or {}, limit=10000)
    total = len(users)
    page = users[offset : offset + limit]
    now = utcnow()
    return {
        "segment": segment_payload(row),
        "total": total,
        "offset": offset,
        "limit": limit,
        "items": [
            {
                "id": user.id,
                "nickname": user.nickname,
                "email": user.email,
                "vip_state": _vip_state(user, now),
                "last_seen_at": user.last_seen_at.isoformat() if user.last_seen_at else None,
                "created_at": user.created_at.isoformat() if user.created_at else None,
            }
            for user in page
        ],
    }
