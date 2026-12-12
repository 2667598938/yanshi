"""Only the manual order that reserved a discount may fulfill it, once."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.exc import SQLAlchemyError

from app import time as clock
from app.models import Audit, MarketingCoupon, User
from app.models.operations import CommerceManualLedger, CommerceManualOrder
from app.tests.conftest import login
from app.tests.test_attachment import ADMIN, upload
from app.tests.test_operations import h, member, setup_contact
from app.tests.test_order_coupons import coupon_status, discount_coupon

BASE = "/api/v1/commerce/manual-orders"
MANAGER = "/api/v1/admin/commerce/manual-orders"


@contextmanager
def days_ago(monkeypatch, days):
    class Earlier(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) - timedelta(days=days)

    with monkeypatch.context() as ctx:
        ctx.setattr(clock, "datetime", Earlier)
        yield


@pytest.fixture
def offer(client, monkeypatch):
    admin = h(login(client, **ADMIN)["access_token"])
    m = member(client, admin, email="coupon-review@test.invalid")
    buyer = h(m["access_token"])
    setup_contact(client, admin)
    policy = client.get("/api/v1/commerce/products").json()["data"]
    assert policy["payment_mode"] == "manual" and not policy["purchasable"]
    with days_ago(monkeypatch, 9):
        code = discount_coupon(client, admin, buyer, "manual_quote_20")

    def create(key):
        return client.post(
            BASE,
            headers=buyer,
            json={"sku": "vip_monthly", "coupon_code": code, "idempotency_key": "offer-" + key},
        )

    def act(no, action, http=client):
        return http.post(
            f"{MANAGER}/{no}/transition",
            headers=admin,
            json={"action": action, "note": "仅作合成核对"},
        )

    def proof(no):
        reply = upload(client, "/api/v1/attachments/image", buyer, biz="proof")
        key = reply.json()["data"]["key"]
        r = client.post(f"{BASE}/{no}/proof", headers=buyer, json={"proof_keys": [key]})
        assert r.status_code == 200 and r.json()["data"]["status"] == "awaiting_review"
        return key

    def counts():
        with client.app.state.session_factory() as db:
            return (
                db.query(CommerceManualLedger).count(),
                db.query(Audit).filter_by(action="commerce.manual.discount_review").count(),
                db.query(Audit).filter_by(action="admin.commerce.manual.fulfill").count(),
                bool(db.get(User, m["user"]["id"]).vip_until),
            )

    return admin, buyer, code, create, act, proof, counts


def race(fn, items):
    barrier = Barrier(len(items), timeout=10)

    def execute(item):
        barrier.wait()
        return fn(item)

    with ThreadPoolExecutor(max_workers=len(items)) as pool:
        return list(pool.map(execute, items))


@pytest.mark.parametrize("opened", [False, True])
def test_expired_quote_no_transfer_or_grant_but_proof_kept(client, offer, monkeypatch, opened):
    admin, buyer, code, create, act, proof, counts = offer
    with days_ago(monkeypatch, 8):
        order = create("initial").json()["data"]
        assert order["discount_locked_until"] and order["discount_cents"] == 380
        no = order["order_no"]
    if opened:
        assert coupon_status(client, buyer, code)["status"] == "active"
    assert client.post(f"{BASE}/{no}/contacted", headers=buyer).status_code == 409
    replay = create("initial").json()["data"]
    assert replay["order_no"] == no and replay["discount_review"] and replay["contacts"] == []
    key = proof(no)
    for _ in range(2):
        rejected = act(no, "confirm")
        assert rejected.status_code == 409 and rejected.json()["code"] == 40977
    assert act(no, "fulfill").status_code == 409
    row = client.get(f"{MANAGER}/{no}", headers=admin).json()["data"]
    assert row["status"] == "awaiting_review" and row["discount_review"]
    assert row["proof_keys"] == [key] and row["confirmed_at"] is None
    assert client.get(
        "/api/v1/attachments/view", headers=admin, params={"key": key}
    ).status_code == 200
    assert counts() == (0, 1, 0, False)


def test_confirmed_before_deadline_stays_locked_until_single_fulfillment(client, offer, monkeypatch):
    admin, buyer, code, create, act, _, counts = offer
    with days_ago(monkeypatch, 8):
        no = create("initial").json()["data"]["order_no"]
        assert act(no, "confirm").status_code == 200
    row = coupon_status(client, buyer, code)
    assert row["status"] == "locked" and row["locked_ref"] == no and not row["used_at"]
    assert create("second").status_code == 409
    assert client.post(
        f"/api/v1/admin/marketing/coupons/{row['id']}/revoke", headers=admin
    ).status_code == 409
    for action in ("reject", "close"):
        assert act(no, action).status_code == 409
    assert counts() == (0, 0, 0, False)
    for _ in range(2):
        assert act(no, "fulfill").status_code == 200
    assert coupon_status(client, buyer, code)["status"] == "used"
    assert counts() == (2, 0, 1, True)
    assert act(no, "refund").status_code == 200
    assert create("after-refund").status_code == 409
    assert coupon_status(client, buyer, code)["status"] == "used"


@pytest.mark.parametrize("case", ["late", "missing", "posted", "prior_release", "mismatched"])
def test_unknown_prior_confirmation_requires_review(client, offer, monkeypatch, case):
    admin, buyer, code, create, act, _, counts = offer
    with days_ago(monkeypatch, 8):
        no = create("legacy").json()["data"]["order_no"]
        assert act(no, "confirm").status_code == 200
    with client.app.state.session_factory() as db:
        order = db.query(CommerceManualOrder).filter_by(order_no=no).one()
        coupon = db.get(MarketingCoupon, order.coupon_id)
        if case == "late":
            order.confirmed_at = coupon.locked_until  # exclusive boundary
        elif case == "missing":
            order.confirmed_at = None
        elif case == "posted":
            db.add(CommerceManualLedger(
                order_id=order.id, account="cash", direction="credit", amount_cents=1520
            ))
        elif case == "prior_release":
            coupon.locked_ref = coupon.locked_at = coupon.locked_until = None
            coupon.status = "active"
        else:
            order.amount_cents += 1
        original = order.confirmed_at
        order.review_note = "原始核对说明"
        db.commit()
    for _ in range(2):
        r = act(no, "fulfill")
        assert r.status_code == 409 and r.json()["code"] == 40977
    row = client.get(f"{MANAGER}/{no}", headers=admin).json()["data"]
    assert row["status"] == "confirmed" and row["discount_review"]
    assert row["review_note"] == "原始核对说明"
    assert row["confirmed_at"] == (original.isoformat() if original else None)
    assert create("later").status_code == 409
    assert counts() == (int(case == "posted"), 1, 0, False)


def test_reassigned_coupon_concurrent_confirmation_and_fulfillment(client, offer, monkeypatch):
    admin, buyer, code, create, act, proof, counts = offer
    with days_ago(monkeypatch, 8):
        old = create("initial").json()["data"]["order_no"]
        old_key = proof(old)
    new = create("new-order").json()["data"]["order_no"]
    assert coupon_status(client, buyer, code)["locked_ref"] == new

    def fire(pair):
        worker = TestClient(client.app)
        try:
            return act(*pair, http=worker).status_code
        finally:
            worker.close()

    assert race(fire, [(old, "confirm"), (new, "confirm")]) == [409, 200]
    assert counts() == (0, 1, 0, False)
    assert act(old, "reject").status_code == 200
    original = client.get(f"{MANAGER}/{old}", headers=admin).json()["data"]
    assert original["status"] == "rejected" and original["proof_keys"] == [old_key]
    assert client.get(
        "/api/v1/attachments/view", headers=admin, params={"key": old_key}
    ).status_code == 200
    assert coupon_status(client, buyer, code)["locked_ref"] == new
    assert race(fire, [(new, "fulfill"), (new, "fulfill")]) == [200, 200]
    assert coupon_status(client, buyer, code)["status"] == "used"
    assert counts() == (2, 1, 1, True)
    with client.app.state.session_factory() as db:
        fulfilled = db.scalars(
            select(CommerceManualOrder).where(CommerceManualOrder.status == "fulfilled")
        ).all()
        assert [(x.order_no, x.discount_cents) for x in fulfilled] == [(new, 380)]


def test_failed_fulfillment_rolls_back_coupon_and_ledger(client, offer):
    _, buyer, code, create, act, _, counts = offer
    no = create("atomic").json()["data"]["order_no"]
    assert act(no, "confirm").status_code == 200

    def failed(mapper, connection, row):
        if row.action == "admin.commerce.manual.fulfill":
            raise SQLAlchemyError("synthetic interruption")

    event.listen(Audit, "before_insert", failed)
    try:
        with pytest.raises(SQLAlchemyError):
            act(no, "fulfill")
    finally:
        event.remove(Audit, "before_insert", failed)
    assert counts() == (0, 0, 0, False)
    assert coupon_status(client, buyer, code)["status"] == "locked"
    assert act(no, "fulfill").status_code == 200
    assert counts() == (2, 0, 1, True)
