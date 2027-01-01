"""Confirmed orders cannot disappear without a settlement or durable audit."""

import pytest

from app.errors import ApiError
from app.models import User
from app.models.operations import CommerceManualLedger, CommerceManualOrder
from app.models.system import Audit
from app.routers import operations
from app.tests.test_help import admin_headers
from app.tests.test_operations import h, manual_action, member
from app.tests.test_order_coupons import coupon_status, discount_coupon

BASE = "/api/v1/commerce/manual-orders"
ADMIN = "/api/v1/admin/commerce/manual-orders"


def prepare(client):
    admin = admin_headers(client)
    person = member(client, admin)
    buyer = h(person["access_token"])
    code = discount_coupon(client, admin, buyer, "manual_audit_discount")
    result = client.post(
        BASE,
        headers=buyer,
        json={"sku": "vip_monthly", "idempotency_key": "confirmed-audit", "coupon_code": code},
    )
    assert result.is_success
    row = result.json()["data"]
    number = row["order_no"]

    def transition(action):
        return client.post(
            f"{ADMIN}/{number}/transition",
            headers=admin,
            json=manual_action(row, action, "核对合成订单"),
        )

    return transition, buyer, code, row, person["user"]["id"]


@pytest.mark.parametrize("action", ["reject", "close"])
def test_confirmed_requires_resolution(client, action):
    transition, buyer, code, row, uid = prepare(client)
    assert transition("confirm").is_success
    assert transition("confirm").status_code == 409
    for attempt in (action, "refund"):
        response = transition(attempt)
        assert response.status_code == 409
    cancel = client.post(f"{BASE}/{row['order_no']}/cancel", headers=buyer)
    assert cancel.status_code == 409
    assert coupon_status(client, buyer, code)["status"] == "locked"
    with client.app.state.session_factory() as db:
        order = db.query(CommerceManualOrder).one()
        assert order.status == "confirmed" and order.confirmed_at is not None
        assert order.cancelled_at is None
        assert db.get(User, uid).vip_until is None
        assert (
            db.query(Audit)
            .filter_by(detail=order.order_no, action="admin.commerce.manual.confirm")
            .count()
            == 1
        )
    assert transition("fulfill").is_success
    assert transition("fulfill").is_success
    assert coupon_status(client, buyer, code)["status"] == "used"
    assert transition("refund").is_success
    assert transition("refund").status_code == 409
    with client.app.state.session_factory() as db:
        assert db.query(CommerceManualOrder).one().status == "refunded"
        cash = db.query(CommerceManualLedger).filter_by(account="cash").all()
        assert sorted((entry.direction, entry.amount_cents) for entry in cash) == [
            ("credit", row["amount_cents"]),
            ("debit", row["amount_cents"]),
        ]


@pytest.mark.parametrize(
    "action,prior",
    [("confirm", "awaiting_contact"), ("fulfill", "confirmed"), ("refund", "fulfilled")],
)
def test_manual_transition_requires_durable_audit(client, monkeypatch, action, prior):
    transition, buyer, code, row, uid = prepare(client)
    for step in ("confirm", "fulfill", "refund"):
        if step == action:
            break
        assert transition(step).is_success

    def snapshot():
        with client.app.state.session_factory() as db:
            order = db.query(CommerceManualOrder).one()
            return (
                order.status,
                order.confirmed_at,
                order.fulfilled_at,
                order.cancelled_at,
                db.get(User, uid).vip_until,
                db.query(CommerceManualLedger).count(),
                db.query(Audit).filter_by(detail=row["order_no"]).count(),
                coupon_status(client, buyer, code)["status"],
            )

    before = snapshot()
    assert before[0] == prior

    def fail(db, *args, **kwargs):
        db.flush()
        raise ApiError(503, 50301, "模拟审计写入中断")

    with monkeypatch.context() as patch:
        patch.setattr(operations, "audit", fail)
        assert transition(action).status_code == 503
    assert snapshot() == before
    assert transition(action).is_success
    assert snapshot()[-2] == before[-2] + 1


def test_unconfirmed_order_can_still_close(client):
    transition, buyer, code, _, _ = prepare(client)
    assert transition("close").is_success
    assert coupon_status(client, buyer, code)["status"] == "active"
