"""营销活动规则引擎、领取履约、事件统计与优惠券。"""

import secrets
from datetime import UTC, timedelta
from decimal import Decimal

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError

from ..database import begin_write_transaction, run_with_locked_retry
from ..errors import ApiError
from ..models import (
    CommerceOrder,
    MarketingCampaign,
    MarketingClaim,
    MarketingCoupon,
    MarketingEvent,
    Message,
    User,
    UserFeatureGrant,
)
from ..models.ai import AIWalletBucket, AIWalletEvent
from ..time import utcnow
from . import segments as segment_service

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
    # 先加写锁再做名额/状态检查；见 database.begin_write_transaction。
    begin_write_transaction(db)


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


def campaign_payload(row, *, admin=False):
    data = {
        "id": row.id,
        "code": row.code,
        "activity_type": row.activity_type,
        "title": row.title,
        "subtitle": row.subtitle,
        "description": row.description,
        "cover_key": row.cover_key,
        "banner_key": row.banner_key,
        "icon": row.icon,
        "status": row.status,
        "starts_at": row.starts_at.isoformat() if row.starts_at else None,
        "ends_at": row.ends_at.isoformat() if row.ends_at else None,
        "audience": row.audience,
        "audience_value": list(row.audience_value or []),
        "total_quota": row.total_quota,
        "per_user_limit": row.per_user_limit,
        "budget_cents": row.budget_cents,
        "unit_cost_cents": row.unit_cost_cents,
        "reward_type": row.reward_type,
        "reward_value": dict(row.reward_value or {}),
        "reward_valid_days": row.reward_valid_days,
        "auto_approve": bool(row.auto_approve),
        "stackable": bool(row.stackable),
        "priority": row.priority,
        "placements": list(row.placements or []),
        "cta_label": row.cta_label,
        "cta_url": row.cta_url,
        "config": dict(row.config or {}),
        "version": row.version,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    if admin:
        data["created_by"] = row.created_by
    return data


def claim_payload(row, db=None):
    data = {
        "claim_no": row.claim_no,
        "campaign_id": row.campaign_id,
        "status": row.status,
        "reward_snapshot": dict(row.reward_snapshot or {}),
        "cost_cents": row.cost_cents,
        "coupon_id": row.coupon_id,
        "note": row.note,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "granted_at": row.granted_at.isoformat() if row.granted_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
    if db is not None and row.coupon_id:
        coupon = db.get(MarketingCoupon, row.coupon_id)
        if coupon:
            data["coupon"] = coupon_payload(coupon)
    return data


def coupon_payload(row):
    return {
        "id": row.id,
        "campaign_id": row.campaign_id,
        "code": row.code,
        "kind": row.kind,
        "value": dict(row.value or {}),
        "status": row.status,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "used_at": row.used_at.isoformat() if row.used_at else None,
        "locked_at": row.locked_at.isoformat() if row.locked_at else None,
        "locked_until": row.locked_until.isoformat() if row.locked_until else None,
        "locked_ref": row.locked_ref,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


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
    return db.scalars(query.order_by(User.id).limit(10000)).all()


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
    if row.audience == "user" and user.id not in set(int(x) for x in (row.audience_value or [])):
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


def list_user_campaigns(db, user, placement="activity"):
    rows = db.scalars(
        select(MarketingCampaign)
        .where(MarketingCampaign.status == "published")
        .order_by(MarketingCampaign.priority.desc(), MarketingCampaign.id.desc())
    ).all()
    items = []
    for row in rows:
        if not _active_window(row):
            continue
        if (
            placement
            and placement not in {"all", "activity"}
            and placement not in set(row.placements or [])
        ):
            continue
        eligible, reason = _eligible(db, row, user)
        if not eligible and row.audience != "all":
            continue
        items.append({**campaign_payload(row), "eligible": eligible, "reason": reason})
        if eligible:
            _record_event(db, row, user, "exposure", utcnow().strftime("%Y-%m-%d"))
    return items


def _record_event(db, campaign, user, kind, event_key=""):
    if not event_key:
        event_key = utcnow().strftime("%Y-%m-%d")
    exists = db.scalar(
        select(MarketingEvent.id).where(
            MarketingEvent.campaign_id == campaign.id,
            MarketingEvent.user_id == user.id,
            MarketingEvent.kind == kind,
            MarketingEvent.event_key == event_key,
        )
    )
    if exists:
        return
    # 并发记录同一事件会撞唯一约束；用 savepoint 吸收冲突，视为已记录，
    # 避免曝光/点击上报裸 500 且不影响外层事务。
    try:
        with db.begin_nested():
            db.add(
                MarketingEvent(
                    campaign_id=campaign.id,
                    user_id=user.id,
                    kind=kind,
                    event_key=event_key[:64],
                )
            )
            db.flush()
    except IntegrityError:
        pass


def record_event(db, user, campaign_id, kind, event_key=""):
    row = db.get(MarketingCampaign, campaign_id)
    if not row:
        raise ApiError(404, 40401, "活动不存在")
    if not _active_window(row):
        raise ApiError(409, 40901, "活动不在进行中")
    _record_event(db, row, user, kind, event_key)
    db.commit()
    return {
        "campaign_id": row.id,
        "kind": kind,
        "event_key": (event_key or utcnow().strftime("%Y-%m-%d")),
    }


def _validate_reward(reward_type, reward_value):
    value = reward_value or {}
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
        if kind == "discount":
            percent = int(value.get("percent_off") or 0)
            if percent <= 0 or percent > 90:
                raise ApiError(400, 40004, "折扣券减免比例必须在 1%-90% 之间")
            if int(value.get("min_amount_cents") or 0) < 0:
                raise ApiError(400, 40004, "折扣券最低消费不能为负")
            if int(value.get("max_discount_cents") or 0) < 0:
                raise ApiError(400, 40004, "折扣券最高抵扣不能为负")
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


def claim_campaign(db, user, campaign_id, idempotency_key, before_commit=None):
    """领取活动奖励；名额/预算/每人限次在写锁内检查，防并发超发。

    before_commit 须可重入（重试时失败尝试已回滚）；幂等命中不调用。
    """
    user_id = user.id
    return run_with_locked_retry(
        db,
        lambda: _claim_campaign_once(
            db, user_id, campaign_id, idempotency_key, before_commit
        ),
    )


def _claim_campaign_once(db, user_id, campaign_id, idempotency_key, before_commit=None):
    # 先取得写锁（SQLite BEGIN IMMEDIATE / PG 活动行锁），再做全部检查；
    # 检查在锁外会让并发请求同时通过名额、预算与每人限次判断。
    _write(db)
    try:
        row = db.scalar(
            select(MarketingCampaign)
            .where(MarketingCampaign.id == campaign_id)
            .with_for_update()
        )
        if not row:
            raise ApiError(404, 40401, "活动不存在")
        if not _active_window(row):
            raise ApiError(409, 40901, "活动不在进行中")
        existing = db.scalar(
            select(MarketingClaim).where(
                MarketingClaim.user_id == user_id,
                MarketingClaim.campaign_id == row.id,
                MarketingClaim.idempotency_key == idempotency_key,
            )
        )
        if existing:
            payload = claim_payload(existing, db)
            db.rollback()  # 只读命中幂等记录，释放写锁
            return payload
        user = db.get(User, user_id)
        if user is None:
            raise ApiError(404, 40401, "用户不存在")
        eligible, reason = _eligible(db, row, user)
        if not eligible:
            raise ApiError(403, 40301, reason)
        user_claims = int(
            db.scalar(
                select(func.count(MarketingClaim.id)).where(
                    MarketingClaim.user_id == user_id,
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

        claim = MarketingClaim(
            claim_no=_claim_no(),
            campaign_id=row.id,
            user_id=user_id,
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
                user_id=user_id,
                kind="participate",
                event_key=claim.claim_no,
            )
        )
        db.flush()
        payload = claim_payload(claim, db)
        if before_commit:
            before_commit(payload)
        db.commit()
        return payload
    except IntegrityError:
        # 唯一约束冲突（同幂等键并发等）转幂等返回，不裸 500。
        db.rollback()
        existing = db.scalar(
            select(MarketingClaim).where(
                MarketingClaim.user_id == user_id,
                MarketingClaim.campaign_id == campaign_id,
                MarketingClaim.idempotency_key == idempotency_key,
            )
        )
        if existing:
            return claim_payload(existing, db)
        raise ApiError(409, 40905, "领取冲突，请重试") from None
    except Exception:
        db.rollback()
        raise

def _grant_reward(db, campaign, claim, user):
    claim.status = "granted"
    claim.granted_at = utcnow()
    snapshot = dict(claim.reward_snapshot or {})
    value = dict(campaign.reward_value or {})
    kind = campaign.reward_type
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
        now = utcnow()
        expires = now + timedelta(days=max(int(campaign.reward_valid_days or 30), 1))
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
        snapshot["token_expires_at"] = expires.isoformat()
    elif kind == "coupon":
        coupon = MarketingCoupon(
            campaign_id=campaign.id,
            user_id=user.id,
            code=_coupon_code(),
            kind=str(value.get("kind") or "membership_days"),
            value=dict(value),
            status="active",
            expires_at=utcnow() + timedelta(days=max(int(campaign.reward_valid_days or 30), 1)),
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
    else:
        raise ApiError(500, 50001, "该奖励需要人工审核或未配置")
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
    return [claim_payload(row, db) for row in rows]


def list_coupons(db, user):
    rows = db.scalars(
        select(MarketingCoupon)
        .where(MarketingCoupon.user_id == user.id)
        .order_by(MarketingCoupon.id.desc())
        .limit(100)
    ).all()
    return [coupon_payload(row) for row in rows]


def redeem_coupon(db, user, code, before_commit=None):
    """兑换优惠券；条件 UPDATE 原子占用 active 券，防并发重复发放。"""
    user_id = user.id
    return run_with_locked_retry(
        db, lambda: _redeem_coupon_once(db, user_id, code, before_commit)
    )


def _redeem_coupon_once(db, user_id, code, before_commit=None):
    _write(db)
    try:
        row = db.scalar(
            select(MarketingCoupon)
            .where(
                MarketingCoupon.user_id == user_id,
                MarketingCoupon.code == code.strip().upper(),
            )
            .with_for_update()
        )
        if not row:
            raise ApiError(404, 40401, "优惠券不存在")
        if row.status != "active":
            raise ApiError(409, 40901, "优惠券已使用或已失效")
        if row.expires_at and _naive(row.expires_at) <= utcnow():
            changed = db.execute(
                update(MarketingCoupon)
                .where(MarketingCoupon.id == row.id, MarketingCoupon.status == "active")
                .values(status="expired")
                .execution_options(synchronize_session=False)
            ).rowcount
            if changed == 1:
                db.commit()
            raise ApiError(409, 40902, "优惠券已过期")
        if row.kind == "discount":
            raise ApiError(409, 40903, "折扣券需在购买时使用")
        # 先校验权益配置，再原子占用；占用失败说明已被并发兑换。
        if row.kind == "membership_days":
            days = int((row.value or {}).get("days") or 0)
            if days <= 0:
                raise ApiError(500, 50001, "优惠券权益无效")
        elif row.kind == "token_units":
            units = int((row.value or {}).get("units") or 0)
            if units <= 0:
                raise ApiError(500, 50001, "优惠券权益无效")
        else:
            raise ApiError(500, 50001, "优惠券类型暂不支持")
        now = utcnow()
        changed = db.execute(
            update(MarketingCoupon)
            .where(MarketingCoupon.id == row.id, MarketingCoupon.status == "active")
            .values(status="used", used_at=now)
            .execution_options(synchronize_session=False)
        ).rowcount
        if changed != 1:
            raise ApiError(409, 40901, "优惠券已使用或已失效")
        # 锁内重读用户，避免基于加锁前的 vip_until 旧快照写回。
        user = db.get(User, user_id)
        if user is None:
            raise ApiError(404, 40401, "用户不存在")
        if row.kind == "membership_days":
            base = user.vip_until if user.vip_until and user.vip_until > now else now
            user.vip_until = base + timedelta(days=days)
        else:
            bucket = AIWalletBucket(
                user_id=user_id,
                grant_key=f"coupon:{row.id}",
                scope="general",
                available=units,
                reserved=0,
                expires_at=now + timedelta(days=30),
            )
            db.add(bucket)
            db.flush()
            db.add(
                AIWalletEvent(
                    bucket_id=bucket.id,
                    actor_id=user_id,
                    kind="grant",
                    available_delta=units,
                    reserved_delta=0,
                )
            )
        db.expire(row)
        payload = coupon_payload(row)
        if before_commit:
            before_commit(payload)
        db.commit()
        return payload
    except IntegrityError:
        db.rollback()
        raise ApiError(409, 40901, "优惠券已使用或已失效") from None
    except Exception:
        db.rollback()
        raise

def admin_list_campaigns(db):
    rows = db.scalars(
        select(MarketingCampaign).order_by(MarketingCampaign.id.desc()).limit(200)
    ).all()
    return [campaign_payload(row, admin=True) for row in rows]


def create_campaign(db, body, actor_id, before_commit=None):
    values = body.model_dump()
    if values["activity_type"] not in ACTIVITY_TYPES:
        raise ApiError(400, 40001, "活动类型无效")
    if values["audience"] not in AUDIENCES:
        raise ApiError(400, 40001, "参与人群无效")
    if values["audience"] == "user" and not values["audience_value"]:
        raise ApiError(400, 40002, "指定用户活动必须选择用户")
    if values["audience"] == "segment" and not values["audience_value"]:
        raise ApiError(400, 40002, "分群活动必须选择至少一个分群")
    starts_at = _naive(values.get("starts_at"))
    ends_at = _naive(values.get("ends_at"))
    if starts_at and ends_at and ends_at <= starts_at:
        raise ApiError(400, 40003, "结束时间必须晚于开始时间")
    _validate_reward(values["reward_type"], values["reward_value"])
    _write(db)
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
        data = campaign_payload(row, admin=True)
        if before_commit:
            before_commit(data)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, 40901, "活动编码已存在") from exc
    return data


def patch_campaign(db, row, body, actor_id, before_commit=None):
    values = body.model_dump(exclude_none=True, exclude={"status"})
    for key in ("starts_at", "ends_at"):
        if key in values:
            values[key] = _naive(values[key])
    if "audience" in values and values["audience"] not in AUDIENCES:
        raise ApiError(400, 40001, "参与人群无效")
    target_audience = values.get("audience", row.audience)
    target_ids = values.get("audience_value", row.audience_value or [])
    if target_audience == "user" and not target_ids:
        raise ApiError(400, 40002, "指定用户活动必须选择用户")
    if target_audience == "segment" and not target_ids:
        raise ApiError(400, 40002, "分群活动必须选择至少一个分群")
    target_reward_type = values.get("reward_type", row.reward_type)
    target_reward_value = values.get("reward_value", row.reward_value or {})
    _validate_reward(target_reward_type, target_reward_value)
    for key, value in values.items():
        setattr(row, key, value)
    row.version += 1
    row.updated_at = utcnow()
    db.flush()
    data = campaign_payload(row, admin=True)
    if before_commit:
        before_commit(data)
    db.commit()
    return data


def set_status(db, row, status, commit=True):
    if status not in STATUSES:
        raise ApiError(400, 40001, "活动状态无效")
    if status == "published":
        if row.ends_at and _naive(row.ends_at) <= utcnow():
            raise ApiError(409, 40901, "活动结束时间已过期，不能发布")
        if not row.audience_value and row.audience == "user":
            raise ApiError(400, 40002, "指定用户活动必须选择用户")
        if not row.audience_value and row.audience == "segment":
            raise ApiError(400, 40002, "分群活动必须选择至少一个分群")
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
    db.flush()
    data = campaign_payload(row, admin=True)
    if commit:
        db.commit()
    return data


def notify_campaign(db, row, commit=True):
    if row.status != "published" or not _active_window(row):
        return 0
    users = _audience_users(db, row)
    sent = 0
    for user in users:
        dedupe = f"campaign:{row.id}:{row.version}"
        if db.scalar(
            select(Message.id).where(Message.user_id == user.id, Message.dedupe_key == dedupe)
        ):
            continue
        db.add(
            Message(
                user_id=user.id,
                kind="campaign",
                title=row.title[:80],
                content=(row.subtitle or row.description or "新的运营活动已上线")[:500],
                link="/activities",
                dedupe_key=dedupe,
            )
        )
        sent += 1
    db.flush()
    if commit:
        db.commit()
    return sent


def admin_list_claims(db, status=""):
    query = select(MarketingClaim).order_by(MarketingClaim.id.desc())
    if status:
        if status not in {"pending", "granted", "rejected", "revoked"}:
            raise ApiError(400, 40001, "领取状态无效")
        query = query.where(MarketingClaim.status == status)
    rows = db.scalars(query.limit(200)).all()
    return [claim_payload(row, db) for row in rows]


def review_claim(db, claim, decision, note, actor_id, before_commit=None):
    claim_id = claim.id
    return run_with_locked_retry(
        db,
        lambda: _review_claim_once(db, claim_id, decision, note, actor_id, before_commit),
    )


def _review_claim_once(db, claim_id, decision, note, actor_id, before_commit=None):
    # 锁内重读状态，防两个管理员并发审核重复发放。
    _write(db)
    try:
        claim = db.scalar(
            select(MarketingClaim).where(MarketingClaim.id == claim_id).with_for_update()
        )
        if claim is None:
            raise ApiError(404, 40401, "领取记录不存在")
        if claim.status != "pending":
            raise ApiError(409, 40901, "该领取记录已处理")
        if decision == "reject":
            claim.status = "rejected"
            claim.note = note[:500]
            claim.reviewed_by = actor_id
            claim.reviewed_at = utcnow()
            db.flush()
            payload = claim_payload(claim, db)
            if before_commit:
                before_commit(payload)
            db.commit()
            return payload
        campaign = db.get(MarketingCampaign, claim.campaign_id)
        if not campaign:
            raise ApiError(404, 40401, "活动不存在")
        user = db.get(User, claim.user_id)
        if not user:
            raise ApiError(404, 40401, "用户不存在")
        _grant_reward(db, campaign, claim, user)
        claim.status = "granted"
        claim.note = note[:500]
        claim.reviewed_by = actor_id
        claim.reviewed_at = utcnow()
        db.flush()
        payload = claim_payload(claim, db)
        if before_commit:
            before_commit(payload)
        db.commit()
        return payload
    except IntegrityError:
        db.rollback()
        raise ApiError(409, 40901, "该领取记录已处理") from None
    except Exception:
        db.rollback()
        raise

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
