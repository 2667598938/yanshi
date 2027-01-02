"""营销活动规则引擎、领取履约、事件统计与优惠券。"""

import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError

from ..database import begin_development_transaction
from ..deps import audit
from ..errors import ApiError
from ..models import (
    Attachment,
    CommerceOrder,
    MarketingCampaign,
    MarketingClaim,
    MarketingCoupon,
    MarketingEvent,
    User,
    UserFeatureGrant,
)
from ..models.ai import AIWalletBucket, AIWalletEvent
from ..serializers import iso
from ..time import utcnow
from . import coupon as coupon_service
from . import scheduled_inbox
from . import segments as segment_service
from .attachments import require_images

STATUSES = {"draft", "published", "paused", "ended", "archived"}
AUDIENCES = {"all", "user", "vip", "new_user", "segment"}
REWARD_TYPES = {"membership_days", "vip_trial", "token_units", "coupon", "feature", "manual"}
ACTIVITY_TYPES = {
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
}
PLACEMENTS = {"activity", "home", "vip", "me", "all"}


def _write(db):
    if (
        db.get_bind().dialect.name == "sqlite"
        and not db.connection().connection.driver_connection.in_transaction
    ):
        begin_development_transaction(db)


def _naive(value):
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value


def _claim_no():
    return "MC" + utcnow().strftime("%Y%m%d") + secrets.token_hex(4).upper()


def _coupon_code():
    return "YSC" + secrets.token_hex(5).upper()


# Legacy campaigns use 0 for the default. The coupon redemption window and
# lifetime of the redeemed credits are independent.
REDEEMED_CREDIT_DAYS = 30


def _reward_days(days):
    return max(int(days or 30), 1)


def _invalid_discount_reward(reward_type, value):
    return (
        reward_type == "coupon"
        and isinstance(value, dict)
        and value.get("kind") == "discount"
        and coupon_service.invalid_discount(value)
    )


def _require_discount_terms(reward_type, value):
    if _invalid_discount_reward(reward_type, value):
        raise ApiError(409, 40908, coupon_service.INVALID_DISCOUNT_MESSAGE)


def _public_campaign_images(db, rows):
    # Legacy records may reference arbitrary personal attachments. Never use
    # the viewer's own privileges to decide what can appear in a campaign.
    keys = list({key for row in rows for key in (row.cover_key, row.banner_key) if key})
    public = set()
    for offset in range(0, len(keys), 500):
        public.update(
            db.scalars(
                select(Attachment.object_key).where(
                    Attachment.object_key.in_(keys[offset : offset + 500]),
                    Attachment.deleted_at.is_(None),
                    Attachment.biz_type == "ops",
                )
            )
        )
    return public


def campaign_payload(row, public_images, *, admin=False):
    data = {
        "id": row.id,
        "code": row.code,
        "activity_type": row.activity_type,
        "title": row.title,
        "subtitle": row.subtitle,
        "description": row.description,
        "cover_key": row.cover_key if row.cover_key in public_images else "",
        "banner_key": row.banner_key if row.banner_key in public_images else "",
        "icon": row.icon,
        "status": row.status,
        "starts_at": iso(row.starts_at),
        "ends_at": iso(row.ends_at),
        "audience": row.audience,
        "total_quota": row.total_quota,
        "per_user_limit": row.per_user_limit,
        "reward_type": row.reward_type,
        "reward_value": dict(row.reward_value or {}),
        "reward_valid_days": row.reward_valid_days,
        "auto_approve": bool(row.auto_approve),
        "stackable": bool(row.stackable),
        "priority": row.priority,
        "placements": list(row.placements or []),
        "cta_label": row.cta_label,
        "cta_url": row.cta_url,
        "version": row.version,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    if row.reward_type == "token_units":
        data["token_valid_days"] = _reward_days(row.reward_valid_days)
    elif row.reward_type == "coupon" and data["reward_value"].get("kind") == "token_units":
        data["token_valid_days"] = REDEEMED_CREDIT_DAYS
    if admin:
        data["unavailable_images"] = [
            field
            for field in ("cover_key", "banner_key")
            if getattr(row, field) and not data[field]
        ]
        if _invalid_discount_reward(row.reward_type, row.reward_value):
            data["reward_issue"] = coupon_service.INVALID_DISCOUNT_REASON
        data["created_by"] = row.created_by
        data["audience_value"] = list(row.audience_value or [])
        data["unit_cost_cents"] = row.unit_cost_cents
        data["budget_cents"] = row.budget_cents
        data["config"] = dict(row.config or {})
        data["inbox_state"] = row.inbox_state
        data["send_inbox"] = row.inbox_state != "off"
    return data


def _claim_payload(row, *, admin=False):
    data = {
        "claim_no": row.claim_no,
        "campaign_id": row.campaign_id,
        "status": row.status,
        "reward_snapshot": dict(row.reward_snapshot or {}),
        "coupon_id": row.coupon_id,
        "note": row.note,
        "reviewed_at": iso(row.reviewed_at),
        "granted_at": iso(row.granted_at),
        "created_at": iso(row.created_at),
    }
    snapshot = data["reward_snapshot"]
    if admin:
        data.update(cost_cents=row.cost_cents, user_id=row.user_id)
        if row.status == "pending" and _invalid_discount_reward(
            snapshot.get("type"), snapshot.get("value")
        ):
            data["reward_issue"] = coupon_service.INVALID_DISCOUNT_REASON
    # Older grants stored naive UTC in their JSON snapshot. Normalize only
    # the response, without moving the deadline or rewriting history.
    if snapshot.get("type") == "token_units" and snapshot.get("token_expires_at"):
        try:
            snapshot["token_expires_at"] = iso(
                _naive(datetime.fromisoformat(snapshot["token_expires_at"]))
            )
        except (ValueError, TypeError):
            snapshot["token_expires_at"] = None
    return data


def claim_payloads(db, rows, *, admin=False):
    ids = [row.coupon_id for row in rows if row.coupon_id]
    tickets = {}
    if ids:
        coupons = db.scalars(select(MarketingCoupon).where(MarketingCoupon.id.in_(ids))).all()
        tickets = {
            (c.user_id, c.id): payload
            for c, payload in zip(coupons, coupon_payloads(db, coupons), strict=True)
        }
    results = []
    for row in rows:
        data = _claim_payload(row, admin=admin)
        if ticket := tickets.get((row.user_id, row.coupon_id)):
            data["coupon"] = ticket
        results.append(data)
    return results


def claim_payload(row, db, *, admin=False):
    return claim_payloads(db, [row], admin=admin)[0]


def coupon_payloads(db, rows, *, admin=False):
    # Read actual wallet grants in one query. A historical redemption may
    # have a different lifetime from today's rule, or no verifiable grant.
    keys = [
        f"coupon:{row.id}" for row in rows if row.kind == "token_units" and row.status == "used"
    ]
    deadlines = {}
    if keys:
        deadlines = {
            (user_id, key): expiry
            for user_id, key, expiry in db.execute(
                select(
                    AIWalletBucket.user_id, AIWalletBucket.grant_key, AIWalletBucket.expires_at
                ).where(
                    AIWalletBucket.grant_key.in_(keys),
                    AIWalletBucket.user_id.in_({row.user_id for row in rows}),
                )
            )
        }
    return [
        coupon_payload(
            row, admin=admin, token_expires_at=deadlines.get((row.user_id, f"coupon:{row.id}"))
        )
        for row in rows
    ]


def coupon_payload(row, *, admin=False, token_expires_at=None):
    reason = coupon_service.unavailable_reason(row)
    if reason and admin:
        reason = coupon_service.INVALID_DISCOUNT_REASON + "，请核对原活动和领取记录"
    data = {
        "id": row.id,
        "campaign_id": row.campaign_id,
        "code": row.code,
        "kind": row.kind,
        "value": row.value if isinstance(row.value, dict) else {},
        "status": "unavailable" if reason else row.status,
        "unavailable_reason": reason or None,
        "expires_at": iso(row.expires_at),
        "used_at": iso(row.used_at),
        "locked_at": row.locked_at.isoformat() if row.locked_at else None,
        "locked_until": row.locked_until.isoformat() if row.locked_until else None,
        "locked_ref": row.locked_ref,
        "created_at": iso(row.created_at),
    }
    if row.kind == "token_units":
        if row.status == "used":
            data["token_expires_at"] = iso(token_expires_at)
        elif row.status == "active":
            if row.expires_at and _naive(row.expires_at) <= utcnow():
                data["status"] = "expired"
            else:
                data["token_valid_days"] = REDEEMED_CREDIT_DAYS
    if admin:
        data["user_id"] = row.user_id
    return data


def _active_window(row, at=None):
    at = at or utcnow()
    if row.status != "published":
        return False
    if row.starts_at and _naive(row.starts_at) > at:
        return False
    return not (row.ends_at and _naive(row.ends_at) <= at)


def _int_values(values):
    result = set()
    for value in values or []:
        try:
            result.add(int(value))
        except (TypeError, ValueError):
            continue
    return result


def _audience_users(db, row):
    query = select(User).where(User.status == "active", User.role == "member")
    if row.audience == "vip":
        query = query.where(
            or_(
                User.vip_permanent.is_(True),
                and_(User.vip_until.is_not(None), User.vip_until > utcnow()),
            )
        )
    elif row.audience == "new_user":
        days = int((row.config or {}).get("new_user_days", 7))
        query = query.where(User.created_at >= utcnow() - timedelta(days=max(days, 0)))
    elif row.audience == "user":
        ids = _int_values(row.audience_value)
        if not ids:
            return []
        query = query.where(User.id.in_(ids))
    elif row.audience == "segment":
        ids = segment_service.resolve_codes(db, row.audience_value)
        if not ids:
            return []
        query = query.where(User.id.in_(ids))
    if ((row.config or {}).get("condition") or {}).get("vip_required"):
        query = query.where(or_(User.vip_permanent.is_(True), User.vip_until > utcnow()))
    return db.scalars(query.order_by(User.id)).all()


def _eligible(db, row, user):
    if user.status != "active":
        return False, "账号不可用"
    if row.audience == "vip" and not (
        user.vip_permanent or (user.vip_until and user.vip_until > utcnow())
    ):
        return False, "仅限会员参与"
    if row.audience == "new_user":
        days = int((row.config or {}).get("new_user_days", 7))
        if user.created_at < utcnow() - timedelta(days=max(days, 0)):
            return False, "仅限新注册用户"
    if row.audience == "user" and user.id not in _int_values(row.audience_value):
        return False, "当前账号不在活动范围"
    if row.audience == "segment" and user.id not in segment_service.resolve_codes(
        db, row.audience_value
    ):
        return False, "当前账号不在活动范围"
    condition = (row.config or {}).get("condition") or {}
    if condition.get("vip_required") and not (
        user.vip_permanent or (user.vip_until and user.vip_until > utcnow())
    ):
        return False, "需要会员身份"
    return True, ""


def list_user_campaigns(db, user, placement="all", campaign_id=None):
    rows = db.scalars(
        select(MarketingCampaign)
        .where(
            MarketingCampaign.status == "published",
            MarketingCampaign.id == campaign_id if campaign_id is not None else True,
        )
        .order_by(MarketingCampaign.priority.desc(), MarketingCampaign.id.desc())
    ).all()
    # Count every application, matching the per-user check under the
    # campaign lock. The public history may be truncated to 100 rows.
    participation = (
        dict(
            db.execute(
                select(MarketingClaim.campaign_id, func.count(MarketingClaim.id))
                .where(MarketingClaim.user_id == user.id)
                .group_by(MarketingClaim.campaign_id)
            ).all()
        )
        if rows
        else {}
    )
    public_images = _public_campaign_images(db, rows)
    items = []
    for row in rows:
        if not _active_window(row):
            continue
        positions = set(row.placements or ["activity"])
        if placement != "all" and "all" not in positions and placement not in positions:
            continue
        eligible, reason = _eligible(db, row, user)
        if not eligible and row.audience != "all":
            continue
        if eligible and _invalid_discount_reward(row.reward_type, row.reward_value):
            eligible, reason = False, coupon_service.INVALID_DISCOUNT_MESSAGE
        if eligible and participation.get(row.id, 0) >= row.per_user_limit:
            eligible, reason = False, "已达到每人参与次数"
        items.append(
            {**campaign_payload(row, public_images), "eligible": eligible, "reason": reason}
        )
        if eligible:
            _record_event(db, row, user, "exposure", utcnow().strftime("%Y-%m-%d"))
    return items


def _record_event(db, campaign, user, kind, event_key=""):
    if not event_key:
        event_key = utcnow().strftime("%Y-%m-%d")
    # 同一用户同时打开多个展示位置，按日只记录一次。
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    db.execute(
        insert(MarketingEvent)
        .values(campaign_id=campaign.id, user_id=user.id, kind=kind, event_key=event_key[:64])
        .on_conflict_do_nothing(index_elements=["campaign_id", "user_id", "kind", "event_key"])
    )


def record_event(db, user, campaign_id, kind, event_key=""):
    row = db.get(MarketingCampaign, campaign_id)
    if not row:
        raise ApiError(404, 40401, "活动不存在")
    if not _active_window(row):
        raise ApiError(409, 40901, "活动不在进行中")
    if not _eligible(db, row, user)[0]:
        raise ApiError(403, 40301, "不在活动范围内")
    _record_event(db, row, user, kind, event_key)
    db.commit()
    return {
        "campaign_id": row.id,
        "kind": kind,
        "event_key": (event_key or utcnow().strftime("%Y-%m-%d")),
    }


def _validate_reward(reward_type, reward_value):
    try:
        _validate_reward_fields(reward_type, reward_value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ApiError(400, 40004, "请检查奖励天数或数量") from exc


def _validate_reward_fields(reward_type, reward_value):
    value = reward_value or {}
    for field in ("days", "units"):
        if field in value and (
            type(value[field]) is not int
            or not 0 <= value[field] <= (36500 if field == "days" else 2_000_000_000)
        ):
            raise ApiError(400, 40004, "奖励天数或数量不在允许范围内")
    if reward_type == "vip_trial" and value.get("days", 1) <= 0:
        raise ApiError(400, 40004, "请填写会员体验天数")
    if reward_type == "membership_days" and int(value.get("days") or 0) <= 0:
        raise ApiError(400, 40004, "会员奖励必须填写正的天数")
    if reward_type == "token_units" and int(value.get("units") or 0) <= 0:
        raise ApiError(400, 40004, "Token 奖励必须填写正的数量")
    if reward_type == "coupon":
        kind = str(value.get("kind") or "membership_days")
        if kind not in {"membership_days", "token_units", "discount"}:
            raise ApiError(400, 40005, "优惠券类型无效")
        if kind == "membership_days" and int(value.get("days") or 0) <= 0:
            raise ApiError(400, 40004, "会员优惠券必须填写正的天数")
        if kind == "token_units" and int(value.get("units") or 0) <= 0:
            raise ApiError(400, 40004, "Token 优惠券必须填写正的数量")
        if kind == "discount" and coupon_service.invalid_discount(value):
            raise ApiError(400, 40004, "折扣券减免比例或金额配置无效")
    if reward_type == "feature" and not str(value.get("feature") or "").strip():
        raise ApiError(400, 40006, "功能权益必须填写标识")


def _used_count(db, campaign):
    return int(
        db.scalar(
            select(func.count(MarketingClaim.id)).where(
                MarketingClaim.campaign_id == campaign.id,
                MarketingClaim.status.in_(["pending", "granted"]),
            )
        )
        or 0
    )


def _used_budget(db, campaign):
    return int(
        db.scalar(
            select(func.coalesce(func.sum(MarketingClaim.cost_cents), 0)).where(
                MarketingClaim.campaign_id == campaign.id,
                MarketingClaim.status.in_(["pending", "granted"]),
            )
        )
        or 0
    )


def claim_campaign(db, user, campaign_id, idempotency_key, expected_version=None):
    # The caller audits only newly issued claims, never a retry receipt.
    # 在核对名额和预算前锁定活动。先锁活动再锁用户，避免并发延长会员时覆盖。
    row = scheduled_inbox.locked(db, MarketingCampaign, campaign_id)
    if not row:
        raise ApiError(404, 40401, "活动不存在")
    existing = db.scalar(
        select(MarketingClaim).where(
            MarketingClaim.user_id == user.id,
            MarketingClaim.campaign_id == row.id,
            MarketingClaim.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return claim_payload(existing, db), False
    if expected_version is not None and expected_version != row.version:
        raise ApiError(409, 40905, "活动已更新，请核对最新奖励和期限后再领取")
    if not _active_window(row):
        raise ApiError(409, 40901, "活动不在进行中")
    user = db.get(User, user.id, with_for_update=True, populate_existing=True)
    eligible, reason = _eligible(db, row, user)
    if not eligible:
        raise ApiError(403, 40301, reason)
    # Legacy published campaigns predate discount validation. Keep existing
    # idempotency receipts readable, but never reserve another invalid award.
    _require_discount_terms(row.reward_type, row.reward_value)
    user_claims = int(
        db.scalar(
            select(func.count(MarketingClaim.id)).where(
                MarketingClaim.user_id == user.id,
                MarketingClaim.campaign_id == row.id,
            )
        )
        or 0
    )
    if user_claims >= row.per_user_limit:
        raise ApiError(409, 40902, "已达到每人参与次数")
    if row.total_quota and _used_count(db, row) >= row.total_quota:
        raise ApiError(409, 40903, "活动名额已满")
    cost = int(row.unit_cost_cents or 0)
    if row.budget_cents and _used_budget(db, row) + cost > row.budget_cents:
        raise ApiError(409, 40904, "活动预算不足")
    if row.reward_type not in REWARD_TYPES:
        raise ApiError(500, 50001, "活动奖励配置无效")

    _write(db)
    claim = MarketingClaim(
        claim_no=_claim_no(),
        campaign_id=row.id,
        user_id=user.id,
        status="pending",
        idempotency_key=idempotency_key,
        cost_cents=cost,
        reward_snapshot={
            "type": row.reward_type,
            "value": dict(row.reward_value or {}),
            "valid_days": row.reward_valid_days,
            "campaign_title": row.title,
        },
    )
    db.add(claim)
    db.flush()
    if row.auto_approve and row.reward_type not in {"manual"}:
        _grant_reward(db, row, claim, user)
    db.add(
        MarketingEvent(
            campaign_id=row.id,
            user_id=user.id,
            kind="participate",
            event_key=claim.claim_no,
        )
    )
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(MarketingClaim).where(
                MarketingClaim.user_id == user.id,
                MarketingClaim.campaign_id == row.id,
                MarketingClaim.idempotency_key == idempotency_key,
            )
        )
        if existing:
            return claim_payload(existing, db), False
        raise
    db.refresh(claim)
    return claim_payload(claim, db), True


def _grant_reward(db, campaign, claim, user):
    snapshot = dict(claim.reward_snapshot or {})
    if not {"value", "type", "valid_days"} <= snapshot.keys():
        raise ApiError(409, 40901, "缺少领取时的奖励信息，请先核对原记录")
    value = dict(snapshot["value"])
    kind = snapshot["type"]
    # A later edit to the campaign cannot change the terms of a pending claim.
    _require_discount_terms(kind, value)
    claim.status = "granted"
    claim.granted_at = utcnow()
    if kind in {"membership_days", "vip_trial"}:
        days = int(value.get("days") or (1 if kind == "vip_trial" else 0))
        if days <= 0:
            raise ApiError(500, 50001, "会员奖励天数无效")
        base = user.vip_until if user.vip_until and user.vip_until > utcnow() else utcnow()
        user.vip_until = base + timedelta(days=days)
        snapshot["vip_until"] = user.vip_until.isoformat()
        snapshot["days"] = days
    elif kind == "token_units":
        units = int(value.get("units") or value.get("amount") or 0)
        if units <= 0:
            raise ApiError(500, 50001, "Token 奖励数量无效")
        expires = claim.granted_at + timedelta(days=_reward_days(snapshot["valid_days"]))
        bucket = AIWalletBucket(
            user_id=user.id,
            grant_key=f"campaign:{campaign.id}:{claim.claim_no}",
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
                actor_id=user.id,
                kind="grant",
                available_delta=units,
                reserved_delta=0,
            )
        )
        snapshot["token_units"] = units
        snapshot["token_expires_at"] = iso(expires)
    elif kind == "coupon":
        coupon = MarketingCoupon(
            campaign_id=campaign.id,
            user_id=user.id,
            code=_coupon_code(),
            kind=str(value.get("kind") or "membership_days"),
            value=dict(value),
            status="active",
            expires_at=claim.granted_at + timedelta(days=_reward_days(snapshot["valid_days"])),
        )
        db.add(coupon)
        db.flush()
        claim.coupon_id = coupon.id
        snapshot["coupon_code"] = coupon.code
    elif kind == "feature":
        feature = str(value.get("feature") or "").strip()
        if not feature:
            raise ApiError(500, 50001, "功能权益标识无效")
        exists = db.scalar(
            select(UserFeatureGrant.id).where(
                UserFeatureGrant.user_id == user.id, UserFeatureGrant.feature == feature
            )
        )
        if exists is None:
            db.add(
                UserFeatureGrant(
                    user_id=user.id,
                    feature=feature,
                    source_request_id=None,
                    granted_by=campaign.created_by,
                )
            )
        snapshot["feature"] = feature
    elif kind == "manual":
        if not claim.note.strip():
            raise ApiError(400, 40001, "请先发放奖励，再填写给领取人的说明")
        snapshot["manual_confirmed"] = True
    else:
        raise ApiError(409, 40901, "奖励信息不完整，请先核对")
    claim.reward_snapshot = snapshot
    db.add(
        MarketingEvent(
            campaign_id=campaign.id,
            user_id=user.id,
            kind="reward",
            event_key=claim.claim_no,
        )
    )


def list_claims(db, user):
    rows = db.scalars(
        select(MarketingClaim)
        .where(MarketingClaim.user_id == user.id)
        .order_by(MarketingClaim.id.desc())
        .limit(100)
    ).all()
    return claim_payloads(db, rows)


def list_coupons(db, user):
    rows = db.scalars(
        select(MarketingCoupon)
        .where(MarketingCoupon.user_id == user.id)
        .order_by(MarketingCoupon.id.desc())
        .limit(100)
    ).all()
    return coupon_payloads(db, rows)


def redeem_coupon(db, user, code):
    _write(db)
    row = db.scalar(
        select(MarketingCoupon)
        .where(MarketingCoupon.user_id == user.id, MarketingCoupon.code == code.strip().upper())
        .with_for_update()
    )
    if not row:
        raise ApiError(404, 40401, "优惠券不存在")
    if row.status != "active":
        raise ApiError(409, 40901, "优惠券已使用或已失效")
    redeemed_at = utcnow()
    if row.expires_at and _naive(row.expires_at) <= redeemed_at:
        row.status = "expired"
        db.commit()
        raise ApiError(409, 40902, "优惠券已过期")
    if row.kind == "discount":
        coupon_service.require_discount_terms(row)
        raise ApiError(409, 40903, "折扣券需在购买时使用")
    if row.kind == "membership_days":
        days = int((row.value or {}).get("days") or 0)
        if days <= 0:
            raise ApiError(500, 50001, "优惠券权益无效")
        base = user.vip_until if user.vip_until and user.vip_until > utcnow() else utcnow()
        user.vip_until = base + timedelta(days=days)
    elif row.kind == "token_units":
        units = int((row.value or {}).get("units") or 0)
        if units <= 0:
            raise ApiError(500, 50001, "优惠券权益无效")
        expires = redeemed_at + timedelta(days=REDEEMED_CREDIT_DAYS)
        bucket = AIWalletBucket(
            user_id=user.id,
            grant_key=f"coupon:{row.id}",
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
                actor_id=user.id,
                kind="grant",
                available_delta=units,
                reserved_delta=0,
            )
        )
    else:
        raise ApiError(500, 50001, "优惠券类型暂不支持")
    row.status = "used"
    row.used_at = redeemed_at
    db.flush()
    db.refresh(row)
    return coupon_payloads(db, [row])[0]


def admin_list_campaigns(db):
    rows = db.scalars(
        select(MarketingCampaign).order_by(MarketingCampaign.id.desc()).limit(200)
    ).all()
    public_images = _public_campaign_images(db, rows)
    return [campaign_payload(row, public_images, admin=True) for row in rows]


def _admin_campaign_payload(db, row):
    return campaign_payload(row, _public_campaign_images(db, [row]), admin=True)


def _validate_conditions(config):
    days = config.get("new_user_days", 7)
    condition = config.get("condition", {})
    if (
        type(days) is not int
        or not 0 <= days <= 36500
        or not isinstance(condition, dict)
        or not isinstance(condition.get("vip_required", False), bool)
    ):
        raise ApiError(400, 40001, "新用户天数或会员条件无效")


def _require_campaign_images(db, cover, banner):
    require_images(db, [key for key in (cover, banner) if key], {"ops"})


def create_campaign(db, body, actor_id):
    values = body.model_dump()
    scheduled_inbox.configure(values)
    _validate_conditions(values["config"])
    if values["activity_type"] not in ACTIVITY_TYPES:
        raise ApiError(400, 40001, "活动类型无效")
    if values["audience"] not in AUDIENCES:
        raise ApiError(400, 40001, "参与人群无效")
    if values["audience"] == "user" and not _int_values(values["audience_value"]):
        raise ApiError(400, 40002, "指定用户活动必须选择用户")
    if values["audience"] == "segment" and not values["audience_value"]:
        raise ApiError(400, 40002, "分群活动必须选择至少一个分群")
    starts_at = _naive(values.get("starts_at"))
    ends_at = _naive(values.get("ends_at"))
    if starts_at and ends_at and ends_at <= starts_at:
        raise ApiError(400, 40003, "结束时间必须晚于开始时间")
    _validate_reward(values["reward_type"], values["reward_value"])
    _write(db)
    _require_campaign_images(db, values["cover_key"], values["banner_key"])
    values["starts_at"] = starts_at
    values["ends_at"] = ends_at
    values["audience_value"] = list(values["audience_value"] or [])
    values["reward_value"] = dict(values["reward_value"] or {})
    values["placements"] = list(values["placements"] or [])
    values["config"] = dict(values["config"] or {})
    row = MarketingCampaign(**values, status="draft", created_by=actor_id)
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, 40901, "活动编码已存在") from exc
    db.refresh(row)
    return _admin_campaign_payload(db, row)


def patch_campaign(db, row, body, actor_id):
    values = body.model_dump(exclude_none=True, exclude={"status"})
    scheduled_inbox.configure(values, row, body)
    _validate_conditions(values.get("config", row.config or {}))
    if "audience" in values and values["audience"] not in AUDIENCES:
        raise ApiError(400, 40001, "参与人群无效")
    target_audience = values.get("audience", row.audience)
    target_ids = values.get("audience_value", row.audience_value or [])
    if target_audience == "user" and not _int_values(target_ids):
        raise ApiError(400, 40002, "指定用户活动必须选择用户")
    if target_audience == "segment" and not target_ids:
        raise ApiError(400, 40002, "分群活动必须选择至少一个分群")
    target_reward_type = values.get("reward_type", row.reward_type)
    target_reward_value = values.get("reward_value", row.reward_value or {})
    _validate_reward(target_reward_type, target_reward_value)
    # Publishing checks both resulting fields together, including legacy values.
    if not (body.status == "published" and row.status != "published"):
        _require_campaign_images(db, values.get("cover_key"), values.get("banner_key"))
    for key, value in values.items():
        setattr(row, key, value)
    if body.status and body.status != row.status:
        return set_status(db, row, body.status)
    row.version += 1
    row.updated_at = utcnow()
    db.flush()
    db.refresh(row)
    return _admin_campaign_payload(db, row), 0


def set_status(db, row, status):
    if status == "published" and row.status == "published":
        return _admin_campaign_payload(db, row), 0
    if status == "published" and row.status not in {"draft", "paused"}:
        raise ApiError(409, 40901, "已结束或归档活动不能再次发布")
    if status not in STATUSES:
        raise ApiError(400, 40001, "活动状态无效")
    if status == "published":
        _require_discount_terms(row.reward_type, row.reward_value)
        if row.ends_at and _naive(row.ends_at) <= utcnow():
            raise ApiError(409, 40901, "活动结束时间已过期，不能发布")
        if not row.audience_value and row.audience == "user":
            raise ApiError(400, 40002, "指定用户活动必须选择用户")
        if not row.audience_value and row.audience == "segment":
            raise ApiError(400, 40002, "分群活动必须选择至少一个分群")
        _require_campaign_images(db, row.cover_key, row.banner_key)
        row.status = "published"
    elif status == "paused":
        if row.status != "published":
            raise ApiError(409, 40902, "只有已发布活动可以暂停")
        row.status = "paused"
    elif status == "ended":
        if row.status not in {"published", "paused"}:
            raise ApiError(409, 40903, "当前活动不能结束")
        row.status = "ended"
    elif status == "archived":
        if row.status not in {"ended", "draft"}:
            raise ApiError(409, 40904, "活动结束后才能归档")
        row.status = "archived"
    elif status == "draft":
        if row.status not in {"draft", "paused"}:
            raise ApiError(409, 40905, "只有草稿或暂停活动可以回到草稿")
        row.status = "draft"
    row.version += 1
    row.updated_at = utcnow()
    sent = scheduled_inbox.dispatch(db, row, utcnow())
    db.flush()
    db.refresh(row)
    return _admin_campaign_payload(db, row), sent


def admin_list_claims(db, status=""):
    query = select(MarketingClaim).order_by(MarketingClaim.id.desc())
    if status:
        if status not in {"pending", "granted", "rejected", "revoked"}:
            raise ApiError(400, 40001, "领取状态无效")
        query = query.where(MarketingClaim.status == status)
    rows = db.scalars(query.limit(200)).all()
    return claim_payloads(db, rows, admin=True)


def review_claim(db, claim, decision, note, actor_id):
    claim = scheduled_inbox.locked(db, MarketingClaim, claim.id)
    if not claim or claim.status != "pending":
        raise ApiError(409, 40901, "该领取记录已处理")
    if decision == "reject":
        claim.status = "rejected"
        claim.note = note[:500]
        claim.reviewed_by = actor_id
        claim.reviewed_at = utcnow()
        db.flush()
        return claim_payload(claim, db, admin=True)
    campaign = db.get(MarketingCampaign, claim.campaign_id)
    if not campaign:
        raise ApiError(404, 40401, "活动不存在")
    user = db.get(User, claim.user_id, with_for_update=True, populate_existing=True)
    if not user or user.status != "active":
        raise ApiError(404, 40401, "用户不存在")
    claim.note = note.strip()[:500]
    _grant_reward(db, campaign, claim, user)
    claim.reviewed_by = actor_id
    claim.reviewed_at = utcnow()
    db.flush()
    db.refresh(claim)
    return claim_payload(claim, db, admin=True)


def admin_stats(db, campaign):
    start = _naive(campaign.starts_at)
    end = _naive(campaign.ends_at) or utcnow()
    participants = int(
        db.scalar(
            select(func.count(func.distinct(MarketingClaim.user_id))).where(
                MarketingClaim.campaign_id == campaign.id
            )
        )
        or 0
    )
    granted = int(
        db.scalar(
            select(func.count(MarketingClaim.id)).where(
                MarketingClaim.campaign_id == campaign.id, MarketingClaim.status == "granted"
            )
        )
        or 0
    )
    exposure_users = int(
        db.scalar(
            select(func.count(func.distinct(MarketingEvent.user_id))).where(
                MarketingEvent.campaign_id == campaign.id,
                MarketingEvent.kind == "exposure",
                MarketingEvent.user_id.is_not(None),
            )
        )
        or 0
    )
    clicks = int(
        db.scalar(
            select(func.count(func.distinct(MarketingEvent.user_id))).where(
                MarketingEvent.campaign_id == campaign.id,
                MarketingEvent.kind == "click",
                MarketingEvent.user_id.is_not(None),
            )
        )
        or 0
    )
    cost = int(
        db.scalar(
            select(func.coalesce(func.sum(MarketingClaim.cost_cents), 0)).where(
                MarketingClaim.campaign_id == campaign.id,
                MarketingClaim.status == "granted",
            )
        )
        or 0
    )
    new_users = int(
        db.scalar(
            select(func.count(User.id)).where(
                User.created_at >= (start or campaign.created_at), User.created_at <= end
            )
        )
        or 0
    )
    granted_claims = db.scalars(
        select(MarketingClaim).where(
            MarketingClaim.campaign_id == campaign.id,
            MarketingClaim.status == "granted",
        )
    ).all()
    member_rewards = sum(
        1
        for item in granted_claims
        if (item.reward_snapshot or {}).get("type") in {"membership_days", "vip_trial"}
    )
    participant_ids = select(MarketingClaim.user_id).where(
        MarketingClaim.campaign_id == campaign.id,
        MarketingClaim.status.in_(["pending", "granted"]),
    )
    orders = int(
        db.scalar(
            select(func.count(CommerceOrder.id)).where(
                CommerceOrder.user_id.in_(participant_ids),
                CommerceOrder.created_at >= (start or campaign.created_at),
                CommerceOrder.created_at <= end,
            )
        )
        or 0
    )
    budget_used = _used_budget(db, campaign)
    return {
        "campaign_id": campaign.id,
        "exposure_users": exposure_users,
        "click_users": clicks,
        "participants": participants,
        "granted": granted,
        "reward_cost_cents": cost,
        "reward_cost_cny": f"{Decimal(cost) / 100:.2f}",
        "new_users": new_users,
        "membership_rewards": member_rewards,
        "related_orders": orders,
        "conversion_rate": round(participants / exposure_users * 100, 2) if exposure_users else 0,
        "budget_cents": campaign.budget_cents,
        "budget_used_cents": budget_used,
        "budget_remaining_cents": max(campaign.budget_cents - budget_used, 0)
        if campaign.budget_cents
        else 0,
    }


def audit_write(db, request, action, user_id, *, detail):
    """Correlate the committed write without saving client keys or coupon codes."""
    request_id = str(uuid4())
    audit(db, request, action, user_id, detail=f"request_id={request_id} {detail}")
    return request_id
