"""订单会员期以实际履约起止为准。未归属的历史权益不能通过当前到期时间反推。"""

from datetime import timedelta

from sqlalchemy import select

from app.errors import ApiError
from app.models.commerce import MembershipTerm
from app.time import utcnow


def record(db, user, order, source, start):
    db.add(
        MembershipTerm(
            source=source,
            order_no=order.order_no,
            user_id=user.id,
            starts_at=start,
            ends_at=user.vip_until,
        )
    )


def evidence(term, user_id, permanent, until, snapshot):
    """只读提示与写锁下冲正共用同一判断，不能据此反推缺失的会员期。"""
    if term is None:
        return "missing"
    if term.user_id != user_id:
        return "mismatch"
    if term.reversed_at:
        return "reversed"
    days = snapshot.get("days")
    if (
        type(days) is not int
        or not 0 < days <= timedelta.max.days
        or term.ends_at - term.starts_at != timedelta(days=days)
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
