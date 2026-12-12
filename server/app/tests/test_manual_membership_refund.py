"""COM-D11-R04: only reverse rights supported by the original manual order."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.exc import SQLAlchemyError

from app import time as clock
from app.models import Audit, User
from app.models.operations import CommerceManualLedger, CommerceManualOrder
from app.models.system import Message
from app.services.operations import manual_finance_summary
from app.tests.conftest import login
from app.tests.test_attachment import ADMIN, upload
from app.tests.test_operations import h, member, setup_contact

BASE = "/api/v1/commerce/manual-orders"
OWNER = "/api/v1/admin/commerce/manual-orders"


@pytest.fixture
def orders(client):
    manager = h(login(client, **ADMIN)["access_token"])
    profile = member(client, manager, email="manual-refund@test.invalid")
    buyer = h(profile["access_token"])
    uid = profile["user"]["id"]
    setup_contact(client, manager)
    policy = client.get("/api/v1/commerce/products").json()["data"]
    assert policy["payment_mode"] == "manual" and not policy["purchasable"]

    def act(no, action="refund", http=client):
        return http.post(
            f"{OWNER}/{no}/transition",
            headers=manager,
            json={"action": action, "note": "合成复核；此备注不进入审计"},
        )

    def purchase(key):
        r = client.post(
            BASE, headers=buyer, json={"sku": "vip_monthly", "idempotency_key": "case-key-" + key}
        )
        assert r.status_code == 200
        no = r.json()["data"]["order_no"]
        image = upload(client, "/api/v1/attachments/image", buyer, biz="proof")
        assert client.post(
            f"{BASE}/{no}/proof",
            headers=buyer,
            json={"proof_keys": [image.json()["data"]["key"]]},
        ).status_code == 200
        assert act(no, "confirm").status_code == 200
        assert act(no, "fulfill").status_code == 200
        return no

    return manager, buyer, uid, purchase, act


def snapshot(client, uid):
    with client.app.state.session_factory() as db:
        u = db.get(User, uid)
        return (
            u.vip_until,
            u.vip_permanent,
            u.manual_vip_fingerprint,
            manual_finance_summary(db),
            db.query(CommerceManualLedger).count(),
            db.query(Message).count(),
        )


def assert_review(client, orders, no, expected):
    manager, buyer, uid, _, act = orders
    before = snapshot(client, uid)
    for _ in range(2):
        response = act(no)
        assert response.status_code == 409 and response.json()["code"] == 40976
        assert "未修改会员权益或现金账" in response.json()["message"]
        assert response.json()["data"] == {"membership_refund_review": response.json()["message"]}
    admin = client.get(f"{OWNER}/{no}", headers=manager).json()["data"]
    own = client.get(f"{BASE}/{no}", headers=buyer).json()["data"]
    assert admin["status"] == own["status"] == "fulfilled"
    assert "待核" in admin["membership_refund_review"]
    assert "membership_refund_review" not in own
    assert snapshot(client, uid) == before
    with client.app.state.session_factory() as db:
        events = db.scalars(
            select(Audit).where(Audit.action.startswith("admin.commerce.manual.refund"))
        ).all()
        assert len(events) == 1
        assert events[0].action == "admin.commerce.manual.refund_review." + expected
        assert events[0].detail == no and events[0].actor_id != uid


def test_expired_membership_refund_never_reduces_new_purchase(client, orders, monkeypatch):
    _, buyer, uid, purchase, _ = orders

    class Earlier(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) - timedelta(days=45)

    with monkeypatch.context() as ctx:
        ctx.setattr(clock, "datetime", Earlier)
        first = purchase("expired")
    assert snapshot(client, uid)[0] < clock.utcnow() - timedelta(days=14)
    second = purchase("new")
    assert_review(client, orders, first, "expired")
    assert snapshot(client, uid)[0] > clock.utcnow() + timedelta(days=29)
    assert client.get(f"{BASE}/{second}", headers=buyer).json()["data"]["status"] == "fulfilled"
    assert client.get("/api/v1/vip/status", headers=buyer).json()["data"]["is_vip"]


@pytest.mark.parametrize("case", ["unknown", "permanent", "ledger", "overwrite", "extended"])
def test_review_boundaries(client, orders, case):
    manager, _, uid, purchase, _ = orders
    first = purchase("first")
    expected = "changed"
    if case == "extended":
        purchase("second")
    elif case == "overwrite":
        until = snapshot(client, uid)[0]
        for day in (until + timedelta(days=4), until):
            r = client.put(
                f"/api/v1/admin/members/{uid}",
                headers=manager,
                json={"vip_action": "set_expiry", "vip_until": day.isoformat(), "note": "合成调权测试"},
            )
            assert r.status_code == 200
        assert snapshot(client, uid)[0] == until and snapshot(client, uid)[2] is None
    else:
        with client.app.state.session_factory() as db:
            order = db.query(CommerceManualOrder).filter_by(order_no=first).one()
            if case == "unknown":
                order.membership_start = order.membership_end = None
                expected = "unknown"
            elif case == "ledger":
                row = db.query(CommerceManualLedger).filter_by(order_id=order.id, account="cash").one()
                row.amount_cents -= 1
                expected = "ledger"
            else:
                db.get(User, uid).vip_permanent = True
            db.commit()
    assert_review(client, orders, first, expected)


@pytest.mark.parametrize("pending", [True, False])
def test_refund_race_exactly_once(client, orders, pending):
    _, _, uid, purchase, act = orders
    no = purchase("race")
    if pending:
        purchase("extension")
    before = snapshot(client, uid)
    barrier = Barrier(2, timeout=10)

    def refund(_):
        worker = TestClient(client.app)
        try:
            barrier.wait()
            return act(no, http=worker).status_code
        finally:
            worker.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = sorted(executor.map(refund, range(2)))
    if pending:
        assert results == [409, 409]
        assert_review(client, orders, no, "changed")
        assert snapshot(client, uid) == before
    else:
        assert results == [200, 409]
        expiry, _, marker, cash, rows, _ = snapshot(client, uid)
        assert marker is None and expiry <= clock.utcnow()
        assert cash["manual_refunded_cents"] == 1900 and cash["manual_net_cents"] == 0
        assert rows == 4
        with client.app.state.session_factory() as db:
            assert db.query(Audit).filter_by(action="admin.commerce.manual.refund").count() == 1


def test_refunding_last_extension_preserves_prepaid_term(client, orders):
    _, _, uid, purchase, act = orders
    purchase("earlier")
    first = snapshot(client, uid)[0]
    second = purchase("later")
    assert snapshot(client, uid)[0] == first + timedelta(days=30)
    assert act(second).status_code == 200
    assert snapshot(client, uid)[0] == first


def test_review_requires_admin_and_no_partial_amount(client, orders):
    manager, buyer, uid, purchase, _ = orders
    no = purchase("role")
    path = f"{OWNER}/{no}/transition"
    before = snapshot(client, uid)
    assert client.post(path, headers=buyer, json={"action": "refund"}).status_code == 403
    assert client.post(
        path, headers=manager, json={"action": "refund", "amount_cents": 30}
    ).status_code == 400
    assert snapshot(client, uid) == before


@pytest.mark.parametrize("pending", [False, True])
def test_refund_audit_failure_never_partially_commits(client, orders, pending):
    _, _, uid, purchase, act = orders
    first = purchase("before")
    if pending:
        purchase("after")
    before = snapshot(client, uid)

    def fail(mapper, connection, row):
        if row.action.startswith("admin.commerce.manual.refund"):
            raise SQLAlchemyError("synthetic audit failure")

    event.listen(Audit, "before_insert", fail)
    try:
        with pytest.raises(SQLAlchemyError):
            act(first)
    finally:
        event.remove(Audit, "before_insert", fail)
    assert snapshot(client, uid) == before
    with client.app.state.session_factory() as db:
        order = db.query(CommerceManualOrder).filter_by(order_no=first).one()
        assert order.status == "fulfilled" and not order.membership_refund_review
