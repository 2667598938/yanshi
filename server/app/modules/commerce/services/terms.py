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


def verify(db, user, order, source):
    term = db.scalar(
        select(MembershipTerm)
        .where(MembershipTerm.source == source, MembershipTerm.order_no == order.order_no)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    days = int(order.product_snapshot.get("days") or 0)
    if (
        not term
        or term.user_id != user.id
        or term.reversed_at
        or term.superseded_at
        or user.vip_permanent
        or term.ends_at != user.vip_until
        or term.ends_at <= utcnow()
        or days <= 0
        or term.starts_at + timedelta(days=days) != term.ends_at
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
