"""COM-D03-R01/R04 and COM-D04-R02, using synthetic payments only."""

from datetime import datetime

import pytest
from sqlalchemy import select

from app.models import CommerceOrder, User, ai
from app.models.ai import AIWalletBucket
from app.models.commerce import MembershipTerm
from app.modules.ai.services import ai_wallet
from app.modules.commerce.services import commerce, terms
from app.modules.operations.services import operations
from app.tests.test_commerce import _make_paid_sandbox_membership, h, member
from app.tests.test_group_v1 import headers
from app.tests.test_operations import setup_contact

BASE = "/api/v1/commerce/"
ADMIN = "/api/v1/admin/commerce/"


def setup_buyer(client):
    admin = headers(client)
    account = member(client, admin)
    assert client.put(ADMIN + "config", headers=admin, json={"payment_mode": "sandbox"}).is_success
    return admin, h(account["access_token"]), account["user"]["id"]


def test_calendar_renewal_crosses_manual_and_online_and_reverses(client, monkeypatch):
    admin, buyer, uid = setup_buyer(client)
    # UTC+8 Jan 31, 01:00. Calculating in UTC would yield the wrong March anchor.
    start = datetime(2027, 1, 30, 17)
    for module in (commerce, terms, operations):
        monkeypatch.setattr(module, "utcnow", lambda: start)
    _make_paid_sandbox_membership(client, admin, buyer, "jan-benefit-001")
    setup_contact(client, admin)
    assert client.put(ADMIN + "config", headers=admin, json={"payment_mode": "manual"}).is_success
    order = client.post(
        BASE + "manual-orders",
        headers=buyer,
        json={"sku": "vip_monthly", "idempotency_key": "feb-benefit-002"},
    ).json()["data"]
    path = ADMIN + f"manual-orders/{order['order_no']}/transition"
    for action in ("confirm", "fulfill", "fulfill"):
        assert client.post(path, headers=admin, json={"action": action}).is_success
    with client.app.state.session_factory() as db:
        periods = db.scalars(select(MembershipTerm).order_by(MembershipTerm.starts_at)).all()
        assert [(row.anchor_day, row.ends_at) for row in periods] == [
            (31, datetime(2027, 2, 27, 17)),
            (31, datetime(2027, 3, 30, 17)),
        ]
        assert db.get(User, uid).vip_until == periods[1].ends_at
    assert client.post(
        path, headers=admin, json={"action": "refund", "note": "核对原会员期"}
    ).is_success
    with client.app.state.session_factory() as db:
        assert db.get(User, uid).vip_until == datetime(2027, 2, 27, 17)


@pytest.mark.parametrize("manual", [False, True])
def test_permanent_is_not_converted_to_calendar_or_sold_again(client, manual):
    admin, buyer, uid = setup_buyer(client)
    if manual:
        setup_contact(client, admin)
        assert client.put(
            ADMIN + "config", headers=admin, json={"payment_mode": "manual"}
        ).is_success
    with client.app.state.session_factory.begin() as db:
        db.get(User, uid).vip_permanent = True
    response = client.post(
        BASE + ("manual-orders" if manual else "orders"),
        headers=buyer,
        json={"sku": "vip_monthly", "idempotency_key": "permanent-001"},
    )
    assert response.status_code == 409
    with client.app.state.session_factory() as db:
        user = db.get(User, uid)
        assert user.vip_permanent and user.vip_until is None
        assert db.query(MembershipTerm).count() == 0


def test_purchase_outlives_gift_and_legacy_deadline(client, monkeypatch):
    admin, buyer, uid = setup_buyer(client)
    pack = {
        "kind": "token",
        "sku": "new-credits",
        "price_cents": 500,
        "title": "学习额度",
        "token_units": 1000,
    }
    created = client.post(ADMIN + "products", headers=admin, json=pack).json()["data"]
    assert created["token_valid_days"] is None and created["gift_valid_days"] == 365
    for i in range(2):
        order = client.post(
            BASE + "orders",
            headers=buyer,
            json={"sku": pack["sku"], "idempotency_key": f"credit-check-{i}"},
        ).json()["data"]
        no = order["order_no"]
        assert order["product"]["token_valid_days"] is None
        if i:
            with client.app.state.session_factory.begin() as db:
                row = db.scalar(select(CommerceOrder).where(CommerceOrder.order_no == no))
                row.product_snapshot = {
                    k: v for k, v in row.product_snapshot.items() if k != "token_valid_days"
                }
        path = BASE + "orders/" + no
        assert client.post(path + "/pay", headers=buyer, json={"provider": "sandbox"}).is_success
        assert client.post(path + "/sandbox-pay", headers=buyer).is_success
    assert client.post(
        ADMIN + "manual-orders/gift",
        headers=admin,
        json={"user_id": uid, "sku": pack["sku"], "note": "隔离赠额"},
    ).is_success
    sessions = client.app.state.session_factory
    with sessions() as db:
        assert ai_wallet.balance(db, uid)["available"] == 3000
        deadline = max(x for x in db.scalars(select(AIWalletBucket.expires_at)) if x)
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: deadline)
    monkeypatch.setattr(ai, "utcnow", lambda: deadline)
    ai_wallet.sweep_expired(sessions)
    with sessions() as db:
        assert ai_wallet.balance(db, uid)["available"] == 1000
        assert ai_wallet.balance(db, uid)["next_expiry"] is None
        assert all(
            row["consistent"] for row in ai_wallet.reconcile_buckets(db, uid, 0, 10)["items"]
        )
