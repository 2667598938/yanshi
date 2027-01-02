"""A coupon must extend the term at redemption, even after an earlier account read."""

from datetime import timedelta

import pytest

from app.errors import ApiError
from app.models import MarketingCoupon, User
from app.services import marketing
from app.time import utcnow


@pytest.mark.parametrize("remaining", [0, 60])
def test_redemption_refreshes_term_after_refund_or_renewal(client, monkeypatch, remaining):
    sessions = client.app.state.session_factory
    now = utcnow()
    monkeypatch.setattr(marketing, "utcnow", lambda: now)
    with sessions.begin() as db:
        buyer = db.query(User).filter_by(email="admin@test.com").one()
        buyer.vip_until = now + timedelta(days=30)
        uid = buyer.id
        db.add(MarketingCoupon(code="EXTEND", user_id=uid, value={"days": 3}))

    with sessions.begin() as request:
        cached = request.get(User, uid)
        # An independent writer commits after authentication, before redemption.
        with sessions.begin() as other:
            other.get(User, uid).vip_until = now + timedelta(days=remaining)
        assert cached.vip_until == now + timedelta(days=30)
        assert marketing.redeem_coupon(request, cached, "extend")["status"] == "used"

    with sessions() as db:
        assert db.get(User, uid).vip_until == now + timedelta(days=remaining + 3)
        assert db.query(MarketingCoupon).filter_by(code="EXTEND").one().used_at == now


def test_redemption_refreshes_already_consumed_coupon(client):
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        uid = db.query(User).filter_by(email="admin@test.com").one().id
        db.add(MarketingCoupon(code="ONCE", user_id=uid, value={"days": 3}))

    with sessions() as request:
        user = request.get(User, uid)
        coupon = request.query(MarketingCoupon).filter_by(code="ONCE").one()
        with sessions.begin() as other:
            marketing.redeem_coupon(other, other.get(User, uid), "ONCE")
            deadline = other.get(User, uid).vip_until
        assert coupon.status == "active"
        with pytest.raises(ApiError) as denied:
            marketing.redeem_coupon(request, user, "ONCE")
        assert denied.value.status == 409
    with sessions() as db:
        assert db.get(User, uid).vip_until == deadline
