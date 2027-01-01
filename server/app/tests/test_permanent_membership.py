"""Protect legacy permanent access from ordinary membership transactions."""

from datetime import timedelta
from uuid import uuid4

import pytest

from app.models import CommerceLedger, CommerceOrder, CommercePayment, User
from app.models.operations import CommerceManualLedger, CommerceManualOrder
from app.models.system import Audit
from app.services import operations
from app.tests.test_help import admin_headers
from app.tests.test_operations import h, member
from app.time import utcnow

STORE = "/api/v1/commerce"
ADMIN = "/api/v1/admin/commerce"


def setup_buyer(client, mode):
    admin = admin_headers(client)
    buyer = member(client, admin)
    if mode == "sandbox":
        assert client.put(ADMIN + "/config", headers=admin, json={"payment_mode": mode}).is_success
    return admin, h(buyer["access_token"]), buyer["user"]["id"]


def set_permanent(client, uid):
    with client.app.state.session_factory.begin() as db:
        user = db.get(User, uid)
        user.vip_permanent = True
        user.vip_until = None


def check_permanent(client, uid):
    with client.app.state.session_factory() as db:
        user = db.get(User, uid)
        assert user.vip_permanent and user.vip_until is None
        for model in (CommerceManualLedger, CommerceLedger):
            assert db.query(model).count() == 0


@pytest.mark.parametrize("mode", ["manual", "sandbox", "gift"])
def test_permanent_rejects_limited_orders_and_gifts(client, mode):
    admin, buyer, uid = setup_buyer(client, mode)
    set_permanent(client, uid)
    for sku in ("vip_monthly", "vip_quarterly", "vip_yearly"):
        if mode == "gift":
            result = client.post(
                ADMIN + "/manual-orders/gift",
                headers=admin,
                json={
                    "request_id": str(uuid4()),
                    "expected_version": 1,
                    "user_id": uid,
                    "sku": sku,
                },
            )
        else:
            path = "/orders" if mode == "sandbox" else "/manual-orders"
            result = client.post(
                STORE + path, headers=buyer, json={"sku": sku, "idempotency_key": "guard-" + sku}
            )
        check_permanent(client, uid)
        assert result.status_code == 409
        assert "永久" in result.json()["message"]
        quote = client.post(STORE + "/quotes", headers=buyer, json={"sku": sku})
        assert quote.status_code == 409
    with client.app.state.session_factory() as db:
        for model in (CommerceManualOrder, CommerceOrder, CommercePayment):
            assert db.query(model).count() == 0


@pytest.mark.parametrize("mode", ["manual", "sandbox"])
def test_legacy_order_rechecks_account_before_payment_or_fulfillment(client, mode):
    admin, buyer, uid = setup_buyer(client, mode)
    path = "/orders" if mode == "sandbox" else "/manual-orders"
    payload = {"sku": "vip_monthly", "idempotency_key": "before-permanent"}
    number = client.post(STORE + path, headers=buyer, json=payload).json()["data"]["order_no"]
    transition = f"{ADMIN}/manual-orders/{number}/transition"
    if mode == "manual":
        assert client.post(transition, headers=admin, json={"action": "confirm"}).is_success
    set_permanent(client, uid)
    replay = client.post(STORE + path, headers=buyer, json=payload)
    assert replay.json()["data"]["order_no"] == number
    if mode == "manual":
        for _ in range(2):
            result = client.post(transition, headers=admin, json={"action": "fulfill"})
            check_permanent(client, uid)
            assert result.status_code == 409
        with client.app.state.session_factory() as db:
            assert db.query(CommerceManualOrder).one().status == "confirmed"
    else:
        payment = f"{STORE}/orders/{number}"
        assert (
            client.post(payment + "/pay", headers=buyer, json={"provider": "sandbox"}).status_code
            == 409
        )
        assert client.post(payment + "/sandbox-pay", headers=buyer).status_code == 409
        check_permanent(client, uid)
        with client.app.state.session_factory() as db:
            assert db.query(CommercePayment).count() == 0
            assert db.query(CommerceOrder).one().payment_status == "pending"


@pytest.mark.parametrize(
    "sku,days", [("vip_monthly", 30), ("vip_quarterly", 90), ("vip_yearly", 365)]
)
@pytest.mark.parametrize("remaining", [10, -10])
def test_limited_manual_renewal_blocks_legacy_refund(client, sku, days, remaining):
    admin, buyer, uid = setup_buyer(client, "manual")
    previous = utcnow() + timedelta(days=remaining)
    with client.app.state.session_factory.begin() as db:
        db.get(User, uid).vip_until = previous
    row = client.post(
        STORE + "/manual-orders",
        headers=buyer,
        json={"sku": sku, "idempotency_key": "limited-" + sku},
    ).json()["data"]
    transition = f"{ADMIN}/manual-orders/{row['order_no']}/transition"
    start = utcnow()
    for action in ("confirm", "fulfill", "fulfill"):
        assert client.post(transition, headers=admin, json={"action": action}).is_success
    with client.app.state.session_factory() as db:
        user = db.get(User, uid)
        assert not user.vip_permanent
        base = user.vip_until - timedelta(days=days)
        if remaining > 0:
            assert base == previous
        else:
            assert start <= base <= utcnow()
        assert db.query(CommerceManualLedger).filter_by(account="membership").one().units == days
        expiry = user.vip_until
    response = client.post(transition, headers=admin, json={"action": "refund", "note": "测试退款"})
    assert response.status_code == 409
    assert "人工对账" in response.json()["message"] and "勿再次转账" in response.json()["message"]
    with client.app.state.session_factory() as db:
        user = db.get(User, uid)
        assert not user.vip_permanent and user.vip_until == expiry
        order = db.query(CommerceManualOrder).one()
        assert order.status == "fulfilled" and order.cancelled_at is None
        entries = db.query(CommerceManualLedger).all()
        assert sorted((e.account, e.direction, e.units, e.amount_cents) for e in entries) == [
            ("cash", "credit", 0, row["amount_cents"]),
            ("membership", "credit", days, row["amount_cents"]),
        ]


@pytest.mark.parametrize("replacement", ["manual", "sandbox", "permanent"])
def test_expired_manual_refund_preserves_later_membership(client, monkeypatch, replacement):
    admin, buyer, uid = setup_buyer(client, "manual")

    def purchase(key):
        response = client.post(
            STORE + "/manual-orders",
            headers=buyer,
            json={"sku": "vip_monthly", "idempotency_key": key},
        )
        assert response.is_success
        url = ADMIN + "/manual-orders/" + response.json()["data"]["order_no"]
        for action in ("confirm", "fulfill"):
            assert client.post(
                url + "/transition", headers=admin, json={"action": action}
            ).is_success
        return url

    with monkeypatch.context() as patch:
        patch.setattr(operations, "utcnow", lambda: utcnow() - timedelta(days=35))
        original = purchase("expired-manual-A")
    with client.app.state.session_factory() as db:
        age = utcnow() - db.get(User, uid).vip_until
        assert timedelta(days=4) < age < timedelta(days=6)

    if replacement == "manual":
        assert purchase("later-manual-B") != original
    elif replacement == "sandbox":
        assert client.put(
            ADMIN + "/config", headers=admin, json={"payment_mode": "sandbox"}
        ).is_success
        order = client.post(
            STORE + "/orders",
            headers=buyer,
            json={"sku": "vip_monthly", "idempotency_key": "later-sandbox-B"},
        ).json()["data"]
        assert client.post(
            f"{STORE}/orders/{order['order_no']}/sandbox-pay", headers=buyer
        ).is_success
    else:
        set_permanent(client, uid)

    def snapshot():
        with client.app.state.session_factory() as db:
            user = db.get(User, uid)
            assert user.vip_permanent == (replacement == "permanent")
            if not user.vip_permanent:
                assert user.vip_until > utcnow() + timedelta(days=29)
            assert db.query(Audit).filter_by(action="admin.commerce.manual.refund").count() == 0
            assert db.query(CommerceManualLedger).filter_by(direction="debit").count() == 0
            return (
                user.vip_until,
                user.vip_expiry_notified_until,
                db.query(CommerceManualOrder.__table__).order_by(CommerceManualOrder.id).all(),
                db.query(CommerceManualLedger.__table__).order_by(CommerceManualLedger.id).all(),
                db.query(CommerceLedger.__table__).order_by(CommerceLedger.id).all(),
            )

    detail = client.get(original, headers=admin).json()["data"]
    assert detail["status"] == "fulfilled"
    before = snapshot()
    for _ in range(2):
        result = client.post(
            original + "/transition",
            headers=admin,
            json={"action": "refund", "note": "已线下退款，请核对"},
        )
        assert result.status_code == 409
        assert "勿再次转账" in result.json()["message"]
        assert snapshot() == before
        assert client.get(original, headers=admin).json()["data"] == detail


def test_confirmed_sandbox_receipt_does_not_convert_permanent_account(client):
    from app.errors import ApiError
    from app.services.commerce import mark_paid

    _, buyer, uid = setup_buyer(client, "sandbox")
    row = client.post(
        STORE + "/orders",
        headers=buyer,
        json={"sku": "vip_monthly", "idempotency_key": "late-sandbox-receipt"},
    ).json()["data"]
    set_permanent(client, uid)
    for _ in range(2):
        with client.app.state.session_factory() as db, pytest.raises(ApiError, match="永久"):
            mark_paid(
                db,
                client.app.state.settings,
                provider="sandbox",
                order_no=row["order_no"],
                provider_trade_no="synthetic-trade",
                event_id="synthetic-paid",
                amount_cents=row["amount_cents"],
                currency=row["currency"],
                payload={},
                source="sandbox",
            )
        check_permanent(client, uid)
        with client.app.state.session_factory() as db:
            order = db.query(CommerceOrder).one()
            assert order.payment_status == "paid" and order.fulfillment_status != "done"
            assert db.query(CommercePayment).one().status == "paid"


@pytest.mark.parametrize("remaining", [10, -10])
@pytest.mark.parametrize("mode", ["gift", "sandbox"])
def test_other_limited_paths_apply_once(client, mode, remaining):
    admin, buyer, uid = setup_buyer(client, mode)
    previous = utcnow() + timedelta(days=remaining)
    with client.app.state.session_factory.begin() as db:
        db.get(User, uid).vip_until = previous
    start = utcnow()
    if mode == "gift":
        result = client.post(
            ADMIN + "/manual-orders/gift",
            headers=admin,
            json={
                "request_id": str(uuid4()),
                "expected_version": 1,
                "user_id": uid,
                "sku": "vip_monthly",
            },
        )
        assert result.is_success
        number = result.json()["data"]["order_no"]
        transition = f"{ADMIN}/manual-orders/{number}/transition"
        assert client.post(transition, headers=admin, json={"action": "fulfill"}).is_success
        assert client.post(transition, headers=admin, json={"action": "refund"}).status_code == 409
        ledger = CommerceManualLedger
    else:
        result = client.post(
            STORE + "/orders",
            headers=buyer,
            json={"sku": "vip_monthly", "idempotency_key": "term-sandbox"},
        )
        number = result.json()["data"]["order_no"]
        for _ in range(2):
            assert client.post(f"{STORE}/orders/{number}/sandbox-pay", headers=buyer).is_success
        ledger = CommerceLedger
    with client.app.state.session_factory() as db:
        user = db.get(User, uid)
        assert not user.vip_permanent
        base = user.vip_until - timedelta(days=30)
        if remaining > 0:
            assert base == previous
        else:
            assert start <= base <= utcnow()
        assert db.query(ledger).filter_by(account="membership").one().units == 30
