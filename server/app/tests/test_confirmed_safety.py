"""Confirmed orders cannot disappear without a settlement or durable audit."""

import pytest

from app.errors import ApiError
from app.models import User
from app.models.ai import AIWalletBucket, AIWalletEvent
from app.models.operations import CommerceManualLedger, CommerceManualOrder
from app.models.system import Audit
from app.routers import operations
from app.tests.test_help import admin_headers
from app.tests.test_operations import h, member
from app.tests.test_order_coupons import coupon_status, discount_coupon

BASE = "/api/v1/commerce/manual-orders"
ADMIN = "/api/v1/admin/commerce/manual-orders"


def prepare(client, *, token=False):
    admin = admin_headers(client)
    person = member(client, admin)
    buyer = h(person["access_token"])
    code = discount_coupon(client, admin, buyer, "manual_audit_discount")
    sku = "vip_monthly"
    if token:
        sku = "audit_token"
        assert client.post(
            "/api/v1/admin/commerce/products",
            headers=admin,
            json={
                "sku": sku,
                "kind": "token",
                "title": "审计测试包",
                "price_cents": 500,
                "token_units": 500,
            },
        ).is_success
    result = client.post(
        BASE,
        headers=buyer,
        json={"sku": sku, "idempotency_key": "confirmed-audit", "coupon_code": code},
    )
    assert result.is_success
    row = result.json()["data"]
    number = row["order_no"]

    def transition(action):
        return client.post(
            f"{ADMIN}/{number}/transition",
            headers=admin,
            json={"action": action, "note": "核对合成订单"},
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
    for _ in range(2):
        assert transition("refund").status_code == 409
    assert coupon_status(client, buyer, code)["status"] == "used"
    with client.app.state.session_factory() as db:
        order = db.query(CommerceManualOrder).one()
        assert order.status == "fulfilled" and order.cancelled_at is None
        entries = db.query(CommerceManualLedger).all()
        assert sorted((e.account, e.direction, e.amount_cents) for e in entries) == [
            ("cash", "credit", row["amount_cents"]),
            ("membership", "credit", row["amount_cents"]),
        ]


def test_unused_token_refund_settles_once(client):
    transition, buyer, code, row, _ = prepare(client, token=True)
    assert transition("confirm").is_success
    assert transition("fulfill").is_success
    assert transition("refund").is_success
    assert transition("refund").status_code == 409
    assert coupon_status(client, buyer, code)["status"] == "used"
    with client.app.state.session_factory() as db:
        assert db.query(CommerceManualOrder).one().status == "refunded"
        cash = db.query(CommerceManualLedger).filter_by(account="cash").all()
        assert sorted((entry.direction, entry.amount_cents) for entry in cash) == [
            ("credit", row["amount_cents"]),
            ("debit", row["amount_cents"]),
        ]
        assert db.query(AIWalletBucket).one().available == 0
        assert db.query(AIWalletEvent).filter_by(kind="refund").one().available_delta == -500
        tokens = db.query(CommerceManualLedger).filter_by(account="token").all()
        assert sorted((e.direction, e.units) for e in tokens) == [("credit", 500), ("debit", 500)]


def test_membership_entry_blocks_even_a_matching_token_bucket(client):
    transition, _, _, row, _ = prepare(client, token=True)
    assert transition("confirm").is_success
    assert transition("fulfill").is_success
    with client.app.state.session_factory.begin() as db:
        db.add(
            CommerceManualLedger(
                order_id=row["id"],
                account="membership",
                direction="credit",
                units=30,
                amount_cents=row["amount_cents"],
            )
        )
    assert transition("refund").status_code == 409
    with client.app.state.session_factory() as db:
        assert db.query(CommerceManualOrder).one().status == "fulfilled"
        assert db.query(AIWalletBucket).one().available == 500
        assert db.query(AIWalletEvent).filter_by(kind="refund").count() == 0
        assert db.query(CommerceManualLedger).filter_by(direction="debit").count() == 0


@pytest.mark.parametrize(
    "action,prior",
    [("confirm", "awaiting_contact"), ("fulfill", "confirmed"), ("refund", "fulfilled")],
)
def test_manual_transition_requires_durable_audit(client, monkeypatch, action, prior):
    # The only refund that can reach the audit write is an unused token purchase.
    transition, buyer, code, row, uid = prepare(client, token=action == "refund")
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
                db.query(AIWalletBucket.available, AIWalletBucket.reserved).all(),
                db.query(AIWalletEvent).count(),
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
