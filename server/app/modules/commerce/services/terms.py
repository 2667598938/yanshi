"""订单会员期以实际履约起止为准。未归属的历史权益不能通过当前到期时间反推。"""

from calendar import monthrange
from datetime import timedelta

from sqlalchemy import select

from app.errors import ApiError
from app.models.commerce import MembershipTerm
from app.time import utcnow

LOCAL = timedelta(hours=8)
# Contract is frozen into new orders. Custom day packs and old snapshots stay fixed-day.
PLANS = {"vip_monthly": (30, 1), "vip_quarterly": (90, 3), "vip_yearly": (365, 12)}


def plan_months(sku, days):
    nominal, months = PLANS.get(sku, (None, None))
    return months if days == nominal else None


def require_eligible(user):
    if user.vip_permanent:
        raise ApiError(409, 40901, "历史永久会员权益已保留，不能转为限期会员，请联系人工核对")


def _end(start, months, anchor):
    local = start + LOCAL
    year, month = divmod(local.month - 1 + months, 12)
    year += local.year
    month += 1
    return (
        local.replace(year=year, month=month, day=min(anchor, monthrange(year, month)[1])) - LOCAL
    )


def fulfill(db, user, order, source, now):
    require_eligible(user)
    snapshot = order.product_snapshot
    days = snapshot.get("days")
    if type(days) is not int or days <= 0:
        raise ApiError(409, 40901, "会员期限异常，请核对原订单")
    start = max(user.vip_until or now, now)
    months = snapshot.get("calendar_months")
    anchor = None
    if months is not None:
        if type(months) is not int or months != plan_months(snapshot.get("sku"), days):
            raise ApiError(409, 40901, "公历会员期与原订单不符，请人工核对")
        if user.vip_until and user.vip_until > now:
            # Only the live predecessor can supply the original anchor.
            anchor = db.scalar(
                select(MembershipTerm.anchor_day).where(
                    MembershipTerm.user_id == user.id,
                    MembershipTerm.ends_at == start,
                    MembershipTerm.reversed_at.is_(None),
                    MembershipTerm.superseded_at.is_(None),
                )
            )
        anchor = anchor or (start + LOCAL).day
        end = _end(start, months, anchor)
    else:
        end = start + timedelta(days=days)
    db.add(
        MembershipTerm(
            source=source,
            order_no=order.order_no,
            user_id=user.id,
            starts_at=start,
            ends_at=end,
            anchor_day=anchor,
        )
    )
    user.vip_until = end
    user.vip_expiry_notified_until = None
    return f"{months} 个月" if months else f"{days} 天"


def evidence(term, user_id, permanent, until, snapshot):
    """只读提示与写锁下冲正共用同一判断，不能据此反推缺失的会员期。"""
    if term is None:
        return "missing"
    if term.user_id != user_id:
        return "mismatch"
    if term.reversed_at:
        return "reversed"
    days = snapshot.get("days")
    if type(days) is not int or not 0 < days <= timedelta.max.days:
        return "mismatch"
    months = snapshot.get("calendar_months")
    if months is None:
        if term.anchor_day is not None or term.ends_at - term.starts_at != timedelta(days=days):
            return "mismatch"
    elif (
        type(months) is not int
        or months != plan_months(snapshot.get("sku"), days)
        or not term.anchor_day
        or not 1 <= term.anchor_day <= 31
        or term.ends_at != _end(term.starts_at, months, term.anchor_day)
    ):
        return "mismatch"
    if term.superseded_at or permanent or term.ends_at != until:
        return "changed"
    if term.ends_at <= utcnow():
        return "expired"
    return "matched"


def verify(db, user, order, source):
    term = db.scalar(
        select(MembershipTerm)
        .where(MembershipTerm.source == source, MembershipTerm.order_no == order.order_no)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        evidence(term, user.id, user.vip_permanent, user.vip_until, order.product_snapshot)
        != "matched"
    ):
        raise ApiError(
            409, 40901, "原订单会员期已变化、已过期或缺少履约证明，请人工核对，未扣减当前权益"
        )
    return term


def reverse(db, user, order, source):
    term = verify(db, user, order, source)
    term.reversed_at = utcnow()
    user.vip_until = term.starts_at
    user.vip_expiry_notified_until = None
