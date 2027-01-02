"""The refundable term must still belong to the original purchase."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from types import SimpleNamespace

import pytest

from app.models import (
    Audit,
    CommerceLedger,
    CommerceOrder,
    CommercePayment,
    CommercePaymentEvent,
    CommerceRefund,
    User,
)
from app.services import commerce
from app.services import payment_adapters as pa
from app.tests.test_commerce import _make_paid_sandbox_membership
from app.tests.test_commerce_reservations import approve, buy, request
from app.time import utcnow


def _online(sessions, number):
    with sessions.begin() as db:
        order = db.query(CommerceOrder).filter_by(order_no=number).one()
        payment = db.query(CommercePayment).filter_by(order_id=order.id).one()
        payment.provider = "wechat"
        payment.provider_trade_no = "fixture-trade"
        return order.user_id


@pytest.mark.parametrize("partial", [False, True])
def test_expired_order_cannot_take_a_later_purchase(client, monkeypatch, partial):
    admin, buyer, number = buy(client)
    sessions = client.app.state.session_factory
    later = utcnow() + timedelta(days=35)
    monkeypatch.setattr(commerce, "utcnow", lambda: later)
    second = _make_paid_sandbox_membership(client, admin, buyer, "replacement-term")
    with sessions() as db:
        uid = db.query(CommerceOrder).filter_by(order_no=number).one().user_id
        deadline = db.get(User, uid).vip_until
        assert deadline == later + timedelta(days=30)
    options = dict(amount_cents=500, benefit_units=7) if partial else {}
    refund = request(client, buyer, number, **options).json()["data"]["refund_no"]
    result = approve(client, admin, refund, benefit_units=7 if partial else None)
    assert result.status_code == 409
    with sessions() as db:
        assert db.get(User, uid).vip_until == deadline
        assert db.query(CommerceRefund).one().status == "requested"
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 0
        assert db.query(CommerceOrder).filter_by(order_no=number).one().refunded_cents == 0
    latest = request(client, buyer, second["order_no"]).json()["data"]["refund_no"]
    assert approve(client, admin, latest).is_success
    with sessions() as db:
        assert db.get(User, uid).vip_until == later


@pytest.mark.parametrize(
    "change",
    [
        "expired",
        "permanent",
        "renewed",
        "replaced",
        "legacy",
        "missing",
        "missing_days",
        "invalid_days",
        "zero_days",
    ],
)
def test_unproven_term_blocks_before_online_dispatch(client, monkeypatch, change):
    admin, buyer, number = buy(client)
    sessions = client.app.state.session_factory
    uid = _online(sessions, number)
    refund = request(client, buyer, number).json()["data"]["refund_no"]
    with sessions.begin() as db:
        user = db.get(User, uid)
        if change == "expired":
            deadline = user.vip_until
            monkeypatch.setattr(commerce, "utcnow", lambda: deadline)
        elif change == "permanent":
            user.vip_permanent = True
        elif change == "renewed":
            user.vip_until += timedelta(days=10)
        elif change == "replaced":
            deadline = user.vip_until
            user.vip_until = None
            db.flush()
            user.vip_until = deadline
        elif change in {"missing_days", "invalid_days", "zero_days"}:
            order = db.query(CommerceOrder).one()
            snapshot = dict(order.product_snapshot)
            snapshot.pop("days")
            if change != "missing_days":
                snapshot["days"] = 0 if change == "zero_days" else "unknown"
            order.product_snapshot = snapshot
            db.query(CommerceRefund).one().benefit_units = None
        elif change == "legacy":
            db.query(CommerceOrder).one().membership_granted_until = None
        else:
            db.query(CommerceLedger).filter_by(account="membership").delete()
        expected = user.vip_until, user.vip_permanent

    def unexpected(*args):
        pytest.fail("must verify the original grant before calling the provider")

    monkeypatch.setattr(pa, "adapter_for", unexpected)
    assert approve(client, admin, refund).status_code == 409
    with sessions() as db:
        user = db.get(User, uid)
        assert (user.vip_until, user.vip_permanent) == expected
        saved = db.query(CommerceRefund).one()
        assert saved.status == "requested" and saved.reviewer_id is None
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 0


@pytest.mark.parametrize("change", ["same_deadline", "renewed", "missing_days"])
def test_late_success_records_money_once_and_keeps_new_term(client, monkeypatch, change):
    admin, buyer, number = buy(client)
    sessions = client.app.state.session_factory
    uid = _online(sessions, number)
    refund = request(client, buyer, number).json()["data"]["refund_no"]

    def result(status):
        return pa.RefundResult("wechat", refund, "remote-refund", status, 1900, {})

    adapter = SimpleNamespace(
        create_refund=lambda *args: result("processing"),
        query_refund=lambda *args: result("success"),
    )
    monkeypatch.setattr(pa, "adapter_for", lambda *args: adapter)
    assert approve(client, admin, refund).json()["data"]["status"] == "processing"
    with sessions.begin() as db:
        user = db.get(User, uid)
        if change == "missing_days":
            order = db.query(CommerceOrder).one()
            order.product_snapshot = {
                k: v for k, v in order.product_snapshot.items() if k != "days"
            }
            assert user.vip_source_order_no == number
        else:
            user.vip_until += timedelta(days=90 if change == "renewed" else 0)
        extended = user.vip_until

    event = pa.RefundNotice(
        "accepted", number, "fixture-trade", 1900, refund, "remote-refund", 1900, "success"
    )
    url = f"/api/v1/admin/commerce/refunds/{refund}/sync"
    start = Barrier(2)

    def callback():
        start.wait(timeout=15)
        with sessions() as db:
            assert commerce._receive_refund(db, adapter, "wechat", event)["received"]

    with ThreadPoolExecutor(2) as pool:
        future = pool.submit(callback)
        start.wait(timeout=15)
        response = client.post(url, headers=admin)
        assert response.status_code in (200, 409)
        future.result(timeout=30)
    with sessions() as db:
        assert commerce._receive_refund(db, adapter, "wechat", event)["received"]
    path = "/api/v1/commerce/orders/" + number
    receipt = client.get(path, headers=buyer).json()["data"]["refunds"][0]
    assert receipt["status"] == "success" and receipt["membership_review_required"]
    review = client.get("/api/v1/admin/commerce/refunds", headers=admin).json()["data"][0]
    assert review["membership_review_required"]
    with sessions() as db:
        assert db.get(User, uid).vip_until == extended
        assert db.query(CommerceOrder).one().refunded_cents == 1900
        assert db.query(CommercePayment).one().status == "refunded"
        assert db.query(CommercePaymentEvent).filter_by(event_id=event.event_id).count() == 1
        debit = db.query(CommerceLedger).filter_by(direction="debit").one()
        assert debit.account == "cash" and debit.amount_cents == 1900
        audit = db.query(Audit).filter_by(action="commerce.refund.membership_review").one()
        assert audit.user_id == uid and audit.detail == refund

    # Closing the operational case must not replay settlement, even when the
    # channel resends its notice after the administrator has reconciled it.
    queue = "/api/v1/admin/commerce/membership-reviews"
    pending = client.get(queue, headers=admin, params={"order_no": number}).json()["data"]
    assert pending["total"] == 1 and pending["items"][0]["refund_no"] == refund
    resolution = client.post(
        f"{queue}/{refund}",
        headers=admin,
        json=dict(
            order_no=number, amount_cents=1900, decision="keep_membership", note="保留后续授权"
        ),
    )
    assert resolution.is_success, resolution.text
    with sessions() as db:
        assert commerce._receive_refund(db, adapter, "wechat", event)["received"]
    assert client.get(queue, headers=admin).json()["data"]["total"] == 0
    with sessions() as db:
        assert db.get(User, uid).vip_until == extended
        assert db.query(CommerceRefund).one().status == "success"
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 1
        assert db.query(CommercePaymentEvent).filter_by(event_id=event.event_id).count() == 1


def test_membership_proof_migration_preserves_history_and_refuses_loss(client, monkeypatch):
    from pathlib import Path

    from alembic.config import Config

    from alembic import command

    root = Path(__file__).resolve().parents[2]
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    state = client.app.state
    monkeypatch.setenv("DATABASE_URL", state.settings.database_url)
    if state.engine.dialect.name == "sqlite":
        command.stamp(cfg, "head")
    admin, buyer, number = buy(client)
    refund = request(client, buyer, number).json()["data"]["refund_no"]
    with pytest.raises(RuntimeError, match="拒绝降级"):
        command.downgrade(cfg, "-1")
    with state.session_factory.begin() as db:
        order = db.query(CommerceOrder).one()
        assert order.membership_granted_until == db.get(User, order.user_id).vip_until
        order.membership_granted_until = None
        db.get(User, order.user_id).vip_source_order_no = None
        db.query(CommerceRefund).one().membership_review_required = True
    with pytest.raises(RuntimeError, match="拒绝降级"):
        command.downgrade(cfg, "-1")
    with state.session_factory.begin() as db:
        row = db.query(CommerceRefund).one()
        assert row.membership_review_required
        row.membership_review_required = False
    command.downgrade(cfg, "-1")
    command.upgrade(cfg, "head")
    command.check(cfg)
    with state.session_factory() as db:
        order = db.query(CommerceOrder).one()
        assert order.order_no == number and order.membership_granted_until is None
        assert db.get(User, order.user_id).vip_source_order_no is None
        assert not db.query(CommerceRefund).one().membership_review_required
    assert approve(client, admin, refund).status_code == 409


def test_out_of_order_partial_results_do_not_lose_verified_cash(client, monkeypatch):
    admin, buyer, number = buy(client)
    sessions = client.app.state.session_factory
    uid = _online(sessions, number)
    with sessions() as db:
        original = db.get(User, uid).vip_until

    def submit(order_no, refund_no, amount, *args):
        status = "failed" if amount == 500 else "processing"
        return pa.RefundResult("wechat", refund_no, "remote-" + refund_no, status, amount, {})

    adapter = SimpleNamespace(create_refund=submit)
    monkeypatch.setattr(pa, "adapter_for", lambda *args: adapter)
    notices = []
    for amount, status in ((500, "failed"), (1400, "processing")):
        res = request(client, buyer, number, amount_cents=amount, benefit_units=7)
        key = res.json()["data"]["refund_no"]
        assert approve(client, admin, key, benefit_units=7).json()["data"]["status"] == status
        notices.append(
            pa.RefundNotice(
                "notice-" + key,
                number,
                "fixture-trade",
                1900,
                key,
                "remote-" + key,
                amount,
                "success",
            )
        )
    for notice in notices * 2:
        with sessions() as db:
            assert commerce._receive_refund(db, adapter, "wechat", notice)["received"]
    with sessions() as db:
        assert db.get(User, uid).vip_until == original - timedelta(days=7)
        assert db.query(CommerceOrder).one().refunded_cents == 1900
        refunds = db.query(CommerceRefund).order_by(CommerceRefund.id).all()
        assert [(r.status, r.membership_review_required) for r in refunds] == [
            ("success", False),
            ("success", True),
        ]
        assert db.query(Audit).filter_by(action="commerce.refund.membership_review").count() == 1
        debits = db.query(CommerceLedger).filter_by(direction="debit")
        assert debits.filter_by(account="membership").one().units == 7
        assert sorted(r.amount_cents for r in debits.filter_by(account="cash")) == [500, 1400]
