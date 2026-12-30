"""临时库、测试密钥与模拟渠道。异常款必须独立留证，不改变原单。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from sqlalchemy import select

from app.errors import ApiError
from app.models import (
    CommerceLedger,
    CommerceOrder,
    CommercePayment,
    CommercePaymentEvent,
    CommerceRefund,
    User,
)
from app.models.commerce import CommerceCheck
from app.services import commerce, commerce_checks
from app.services import payment_adapters as pa
from app.tests.test_checkout import ADMIN, BASE, SKU
from app.tests.test_commerce_notices import paid, setup_refund
from app.tests.test_order_coupons import coupon_status
from app.tests.test_order_recovery import setup
from app.tests.test_payment_adapters import pem_pair
from app.tests.test_payment_sync import interrupted

CHECKS = ADMIN + "checks"


@pytest.fixture
def receipts(client, monkeypatch):
    admin, user, code, url = setup(client)
    no = url.rsplit("/", 1)[1]
    private, public = pem_pair()
    settings = client.app.state.settings
    assert not settings.commerce_online_enabled
    network = Mock(side_effect=AssertionError("禁止访问真实渠道"))
    monkeypatch.setattr(httpx, "post", network)
    monkeypatch.setattr(httpx, "get", network)
    monkeypatch.setattr(settings, "alipay_app_id", "test-app")
    monkeypatch.setattr(settings, "alipay_seller_id", "test-merchant")
    monkeypatch.setattr(settings, "alipay_private_key", private)
    monkeypatch.setattr(settings, "alipay_public_key", public)
    monkeypatch.setattr(settings, "commerce_online_enabled", True)
    assert client.put(ADMIN + "config", headers=admin, json={"payment_mode": "alipay"}).is_success

    def notify(trade, event, *, tamper=False, **changes):
        form = (
            dict(
                app_id="test-app",
                seller_id="test-merchant",
                out_trade_no=no,
                trade_no=trade,
                notify_id=event,
                total_amount="15.20",
                trade_status="TRADE_SUCCESS",
            )
            | changes
        )
        form["sign"] = pa.AlipayAdapter(settings)._sign(form)
        if tamper:
            form["trade_no"] += "-tampered"
        return client.post(BASE + "webhooks/alipay", data=form)

    def start():
        assert client.post(url + "/pay", headers=user, json={"provider": "alipay"}).is_success

    yield SimpleNamespace(
        no=no,
        user=user,
        admin=admin,
        code=code,
        url=url,
        start=start,
        notify=notify,
        settings=settings,
    )
    network.assert_not_called()


def test_concurrent_distinct_payments_and_event_replay(client, receipts):
    p = receipts
    p.start()
    barrier = Barrier(2)

    def pay(trade):
        barrier.wait(timeout=10)
        return p.notify(trade, "notify-" + trade)

    with ThreadPoolExecutor(2) as pool:
        assert all(r.text == "success" for r in pool.map(pay, ("one", "two")))
    with client.app.state.session_factory() as db:
        original = db.scalars(select(CommercePayment).filter_by(status="paid")).one()
        extra = db.scalars(select(CommercePayment).filter_by(status="duplicate_paid")).one()
        first, second = original.provider_trade_no, extra.provider_trade_no
        verified = original.verified_at
        order = db.get(CommerceOrder, original.order_id)
        expiry = db.get(User, order.user_id).vip_until
        assert expiry and order.status == "fulfilled"
    for trade in (first, second):
        assert p.notify(trade, "notify-" + trade).text == "success"
        assert p.notify(trade, "new-" + trade).text == "success"
    assert p.notify(second, "notify-" + first).status_code == 409
    assert p.notify("third", "notify-" + second).status_code == 409
    assert p.notify(first, "wrong-total", total_amount="15.21").status_code == 400
    assert coupon_status(client, p.user, p.code)["status"] == "used"
    detail = client.get(p.url, headers=p.user).json()["data"]
    assert [item["provider_trade_no"] for item in detail["payments"]] == [first]
    with client.app.state.session_factory() as db:
        assert db.get(User, order.user_id).vip_until == expiry
        assert db.get(CommercePayment, original.id).verified_at == verified
        assert db.query(CommercePayment).count() == 2
        assert db.query(CommercePaymentEvent).count() == 4
        check = db.scalars(select(CommerceCheck)).one()
        assert check.subject == f"payment-{extra.id}" and check.status == "duplicate_paid"
        assert check.snapshot["trade_no"] == first and check.snapshot["remote_trade"] == second
        assert sorted(db.scalars(select(CommerceLedger.account))) == ["cash", "membership"]
        assert not db.scalar(select(CommerceRefund.id))


def test_signed_late_payment_keeps_closed_order_and_reused_coupon(client, receipts):
    p = receipts
    assert client.post(p.url + "/cancel", headers=p.user).is_success
    new = client.post(
        BASE + "orders",
        headers=p.user,
        json=dict(sku=SKU, coupon_code=p.code, idempotency_key="reused-coupon"),
    ).json()["data"]
    with client.app.state.session_factory() as db:
        closed = db.scalar(select(CommerceOrder).filter_by(order_no=p.no))
        assert closed.closed_at
    assert p.notify("late", "bad", tamper=True).status_code == 400
    for bad in [dict(seller_id="other"), dict(app_id="other"), dict(total_amount="19.00")]:
        assert p.notify("late", "bad", **bad).status_code == 400
    assert p.notify("late", "unpaid", trade_status="TRADE_CLOSED").text == "success"
    with client.app.state.session_factory() as db:
        assert not db.scalar(select(CommercePayment.id))
        assert not db.scalar(select(CommercePaymentEvent.id))
    for event in ("late-event", "late-event", "new-event"):
        assert p.notify("late", event).text == "success"
    assert p.notify("late", "foreign-order", out_trade_no=new["order_no"]).status_code == 409
    assert p.notify("other", "late-event", out_trade_no=new["order_no"]).status_code == 409
    assert (
        client.post(p.url + "/pay", headers=p.user, json={"provider": "alipay"}).status_code == 409
    )
    assert coupon_status(client, p.user, p.code)["locked_ref"] == new["order_no"]
    with client.app.state.session_factory() as db:
        order = db.get(CommerceOrder, closed.id)
        assert order.status == order.payment_status == "closed"
        assert (order.closed_at, order.paid_at, order.fulfillment_status) == (
            closed.closed_at,
            None,
            "none",
        )
        assert db.scalars(select(CommercePayment)).one().status == "paid_after_close"
        check = db.scalars(select(CommerceCheck)).one()
        assert check.snapshot["closed_at"] and check.snapshot["trade_no"] is None
        assert not db.scalar(select(CommerceLedger.id))
        assert not db.scalar(select(CommerceRefund.id))
        assert commerce_checks._claim(db, order.closed_at.date(), "payment") is None


def test_admin_review_is_auditable_and_never_reopened(client, receipts):
    p = receipts
    assert client.post(p.url + "/cancel", headers=p.user).is_success
    assert p.notify("late", "late-id").text == "success"
    queue = CHECKS + "/exceptions"
    assert client.get(queue, headers=p.user).status_code == 403
    data = client.get(queue, headers=p.admin).json()["data"]
    assert data["counts"] == {"paid_after_close": 1} and data["total"] == 1
    (row,) = data["items"]
    assert row["source"] == "webhook" and row["event_id"] == "late-id"
    assert row["remote_cents"] == row["local_cents"] == 1520
    day = row["checked_at"][:10]
    assert not client.get(queue + "?offset=1", headers=p.admin).json()["data"]["items"]
    review = CHECKS + "/" + row["subject"] + "/review"
    body = {"note": "凭证 128，待原路核对"}
    assert client.post(review, headers=p.user, json=body).status_code == 403
    for status in [200, 409]:
        assert client.post(review, headers=p.admin, json=body).status_code == status
    assert p.notify("late", "retry").text == "success"
    assert client.get(queue, headers=p.admin).json()["data"]["total"] == 0
    report = client.get(CHECKS + "?day=" + day, headers=p.admin).json()["data"]
    (item,) = report["items"]
    assert report["total"] == 1 and item["reviewer_id"] and item["reviewed_at"]
    assert item["note"] == body["note"] and item["event_id"] == "late-id"
    csv = client.get(CHECKS + "/export?day=" + day, headers=p.admin).text
    assert "late-id" in csv and "paid_after_close" in csv and body["note"] in csv
    assert client.get(p.url, headers=p.user).json()["data"]["payments"] == []


def test_repeated_money_never_recovers_interrupted_fulfillment(client, receipts, monkeypatch):
    p = receipts
    p.start()
    with monkeypatch.context() as m:
        m.setattr(commerce, "_fulfill", lambda *a: None)
        assert p.notify("primary", "first").is_success
    assert p.notify("extra", "second").is_success
    assert coupon_status(client, p.user, p.code)["status"] == "locked"
    with client.app.state.session_factory() as db:
        assert db.scalars(select(CommerceOrder.status)).one() == "paid"
        assert not db.scalar(select(CommerceLedger.id))
    assert p.notify("primary", "first").is_success
    assert coupon_status(client, p.user, p.code)["status"] == "used"


def test_different_signed_query_after_callback_is_preserved(client, interrupted, monkeypatch):
    p = interrupted
    event = pa.WebhookEvent(
        "callback", p.no, "original", 1520, "CNY", True, {"trade_state": "SUCCESS"}
    )
    monkeypatch.setattr(pa.WechatPayAdapter, "verify_webhook", lambda *a: event)

    def query(*args, **kwargs):
        assert client.post(BASE + "webhooks/wechat", content="{}").is_success
        return p.response(transaction_id="extra")

    p.query.side_effect = query
    data = p.sync().json()["data"]
    assert data["status"] == "fulfilled" and len(data["payments"]) == 1
    with client.app.state.session_factory() as db:
        check = db.scalars(select(CommerceCheck)).one()
        assert check.status == "duplicate_paid" and check.snapshot["source"] == "query"
        assert (
            check.snapshot["remote_trade"] == "extra" and check.snapshot["trade_no"] == "original"
        )
        assert sorted(db.scalars(select(CommerceLedger.account))) == ["cash", "membership"]


def test_extra_payment_does_not_change_normal_refund(paid):
    db, order, payment = paid
    refund = setup_refund(paid)

    def receive(trade, event, **changes):
        params = dict(
            provider="wechat",
            order_no=order.order_no,
            provider_trade_no=trade,
            event_id=event,
            amount_cents=order.amount_cents,
            currency="CNY",
            payload={},
        )
        commerce.mark_paid(db, None, **(params | changes))

    for bad in [dict(currency="USD"), dict(amount_cents=True), dict(provider_trade_no=" ")]:
        with pytest.raises(ApiError):
            receive("extra", "bad", **bad)
        db.rollback()
    receive("extra", "extra-id")
    assert commerce._lock_refund(db, refund.refund_no)[2].id == payment.id
    commerce._settle_refund_success(db, refund, "ref1")
    receive("trade", "original-replay")
    receive("extra", "extra-id")
    receive("late", "third")
    assert (
        order.status == payment.status == "refunded" and order.refunded_cents == order.amount_cents
    )
    assert db.query(CommerceRefund).count() == 1
    assert db.query(CommerceCheck).filter_by(status="duplicate_paid").count() == 2
    assert db.query(CommerceLedger).filter_by(account="membership").count() == 2


@pytest.mark.parametrize("state", ["pending", "closed", "fulfilled"])
def test_reconciliation_only_records_exceptions(client, interrupted, state, monkeypatch):
    p = interrupted
    sessions = client.app.state.session_factory
    settings = client.app.state.settings
    if state == "fulfilled":
        assert p.sync().is_success
    with sessions() as db:
        original = db.scalars(select(CommercePayment)).one()
        order = db.get(CommerceOrder, original.order_id)
        if state == "closed":
            # 旧系统可能保留已关单的商户下单记录。
            order.status = order.payment_status = original.status = "closed"
            order.closed_at = original.created_at
            db.commit()
        day = original.created_at.date()
    monkeypatch.setattr(settings, "commerce_online_enabled", False)
    monkeypatch.setattr(settings, "commerce_reconciliation_enabled", True)
    p.query.reset_mock()
    p.query.return_value = p.response(transaction_id="from-batch")
    assert commerce_checks.reconcile(sessions, settings, day) == 1
    assert commerce_checks.reconcile(sessions, settings, day) == 0
    p.query.assert_called_once()
    with sessions() as db:
        assert db.get(CommerceOrder, order.id).status == state
        assert db.get(CommercePayment, original.id).provider_trade_no == original.provider_trade_no
        assert db.query(CommerceLedger).count() == (2 if state == "fulfilled" else 0)
        queue = commerce_checks.pending_receipts(db)
        if state == "pending":
            assert not queue["items"] and db.query(CommercePayment).count() == 1
        else:
            (row,) = queue["items"]
            assert row["source"] == "reconciliation" and row["remote_trade"] == "from-batch"
            assert row["status"] == (
                "duplicate_paid" if state == "fulfilled" else "paid_after_close"
            )


def test_receipt_and_event_rollback_together_on_check_failure(client, receipts):
    from sqlalchemy import event
    from sqlalchemy.exc import IntegrityError

    def fail(*args):
        raise IntegrityError("test", {}, RuntimeError("cannot persist evidence"))

    p = receipts
    assert client.post(p.url + "/cancel", headers=p.user).is_success
    event.listen(CommerceCheck, "before_insert", fail)
    try:
        assert p.notify("lost", "retry-me").status_code == 409
    finally:
        event.remove(CommerceCheck, "before_insert", fail)
    with client.app.state.session_factory() as db:
        assert not db.scalar(select(CommercePayment.id))
        assert not db.scalar(select(CommercePaymentEvent.id))
    assert p.notify("lost", "retry-me").text == "success"
    with client.app.state.session_factory() as db:
        assert db.scalars(select(CommerceCheck.status)).one() == "paid_after_close"
