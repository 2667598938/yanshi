"""Regression checks with synthetic payments only. No external merchant access."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app.models import CommerceLedger, CommerceOrder, CommercePayment, CommerceRefund
from app.modules.commerce.services import payment_adapters
from app.tests.test_commerce import _make_paid_sandbox_membership, h, member
from app.tests.test_group_v1 import headers

REFUNDS = "/api/v1/commerce/refunds"
ADMIN = "/api/v1/admin/commerce/refunds/"


def paid_order(client):
    admin = headers(client)
    buyer = h(member(client, admin)["access_token"])
    response = client.put(
        "/api/v1/admin/commerce/config", headers=admin, json={"payment_mode": "sandbox"}
    )
    assert response.status_code == 200
    order = _make_paid_sandbox_membership(client, admin, buyer, "refund-test")
    return admin, buyer, {"order_no": order["order_no"], "reason": "模拟退款"}


def submit(client, buyer, body):
    response = client.post(REFUNDS, headers=buyer, json=body)
    assert response.status_code == 200
    return response.json()["data"]["refund_no"]


def approve(client, admin, number):
    return client.post(ADMIN + number + "/review", headers=admin, json={"decision": "approve"})


def payment(db):
    return db.query(CommercePayment).filter_by(status="paid").one()


def unchanged(client, buyer):
    assert client.get("/api/v1/vip/status", headers=buyer).json()["data"]["is_vip"] is True
    with client.app.state.session_factory() as db:
        order = db.query(CommerceOrder).one()
        assert order.status == "fulfilled" and order.refunded_cents == 0
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 0
        assert db.query(CommerceRefund).filter_by(status="success").count() == 0


@pytest.mark.parametrize("case", ["missing", "partial", "amount", "currency", "historical"])
def test_review_requires_paid_full_order(client, case):
    admin, buyer, body = paid_order(client)
    if case == "partial":
        body["amount_cents"] = 1
    number = submit(client, buyer, body)
    with client.app.state.session_factory() as db:
        row = payment(db)
        if case == "missing":
            row.status = "closed"
        if case == "amount":
            row.amount_cents -= 1
        if case == "currency":
            row.currency = "USD"
        if case == "historical":
            order = db.query(CommerceOrder).one()
            order.refunded_cents = 1
            order.status = "partially_refunded"
        db.commit()
    result = approve(client, admin, number)
    assert result.status_code == 409 and result.json()["code"] == 40901
    if case != "historical":
        unchanged(client, buyer)
    else:
        with client.app.state.session_factory() as db:
            assert db.query(CommerceOrder).one().refunded_cents == 1
            assert not db.query(CommerceLedger).filter_by(direction="debit").count()


@pytest.mark.parametrize(
    "bad", ["zero", "number", "order", "channel", "failed", "async_zero", "changed_id"]
)
def test_channel_evidence_required_and_retry_uses_one_refund(client, monkeypatch, bad):
    admin, buyer, body = paid_order(client)
    with client.app.state.session_factory() as db:
        payment(db).provider = "wechat"
        db.commit()
    number = submit(client, buyer, body)
    asynchronous = bad in {"async_zero", "changed_id"}
    calls = []

    class Stub:
        def create_refund(self, order_no, refund_no, amount, total, reason):
            calls.append(refund_no)
            return (
                payment_adapters.RefundResult(
                    "wechat",
                    refund_no,
                    "local-1",
                    "processing" if asynchronous else "success",
                    amount,
                    {},
                )
                if asynchronous or len(calls) > 1
                else self.wrong()
            )

        def wrong(self):
            return payment_adapters.RefundResult(
                "alipay" if bad == "channel" else "wechat",
                "other" if bad == "number" else number,
                "local-2" if bad == "changed_id" else "local-1",
                "failed" if bad == "failed" else "success",
                0 if bad in {"zero", "async_zero"} else 1900,
                {"out_trade_no": "another"} if bad == "order" else {},
            )

        def query_refund(self, refund_no):
            calls.append(refund_no)
            if asynchronous and len(calls) == 2:
                return self.wrong()
            return payment_adapters.RefundResult("wechat", number, "local-1", "success", 1900, {})

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    assert approve(client, buyer, number).status_code == 403
    result = approve(client, admin, number)
    url = ADMIN + number + "/sync"
    if asynchronous:
        assert result.json()["data"]["status"] == "processing"
        unchanged(client, buyer)
        result = client.post(url, headers=admin)
    if bad == "failed":
        assert result.status_code == 200 and result.json()["data"]["status"] == "failed"
    else:
        assert result.status_code == 502 and result.json()["code"] == 50201
    unchanged(client, buyer)
    assert client.post(REFUNDS, headers=buyer, json=body).status_code == 409
    if bad != "failed":
        assert approve(client, admin, number).status_code == 409
        retried = client.post(url, headers=admin)
    else:
        retried = approve(client, admin, number)
    assert retried.status_code == 200 and retried.json()["data"]["status"] == "success"
    assert approve(client, admin, number).status_code == 409
    assert client.post(url, headers=admin).status_code == 409
    assert calls == [number] * (3 if asynchronous else 2)
    with client.app.state.session_factory() as db:
        assert db.query(CommerceOrder).one().refunded_cents == 1900
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 2


def race(operation):
    barrier = Barrier(2, timeout=10)

    def run(_):
        barrier.wait()
        return operation()

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(run, range(2)))


def test_refund_request_and_review_are_serialized(client):
    admin, buyer, body = paid_order(client)
    results = race(lambda: client.post(REFUNDS, headers=buyer, json=body))
    assert sorted(response.status_code for response in results) == [200, 409]
    number = next(r.json()["data"]["refund_no"] for r in results if r.status_code == 200)
    results = race(lambda: approve(client, admin, number))
    assert sorted(response.status_code for response in results) == [200, 409]
    with client.app.state.session_factory() as db:
        assert db.query(CommerceRefund).count() == 1
        assert db.query(CommerceOrder).one().refunded_cents == 1900
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 2


def test_manual_fulfillment_and_refund_once(client):
    from app.models.operations import CommerceManualLedger
    from app.tests.test_operations import setup_contact

    admin = headers(client)
    buyer = h(member(client, admin)["access_token"])
    setup_contact(client, admin)
    order = client.post(
        "/api/v1/commerce/manual-orders",
        headers=buyer,
        json={"sku": "vip_monthly", "idempotency_key": "manual-repeat"},
    ).json()["data"]
    url = f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition"

    def transition(action):
        return client.post(url, headers=admin, json={"action": action, "note": "合成订单复验"})

    assert transition("confirm").status_code == 200
    assert [r.status_code for r in race(lambda: transition("fulfill"))] == [200, 200]
    with client.app.state.session_factory() as db:
        assert db.query(CommerceManualLedger).filter_by(direction="credit").count() == 2
    assert sorted(r.status_code for r in race(lambda: transition("refund"))) == [200, 409]
    with client.app.state.session_factory() as db:
        assert db.query(CommerceManualLedger).filter_by(direction="debit").count() == 2
    assert client.get("/api/v1/vip/status", headers=buyer).json()["data"]["is_vip"] is False


def test_manual_audit_commits_with_operation(client, monkeypatch):
    from app.errors import ApiError
    from app.models import Audit
    from app.models.operations import CommerceManualOrder
    from app.tests.test_operations import setup_contact

    admin = headers(client)
    buyer = h(member(client, admin)["access_token"])
    setup_contact(client, admin)
    result = client.post(
        "/api/v1/commerce/manual-orders",
        headers=buyer,
        json={"sku": "vip_monthly", "idempotency_key": "audit-order"},
    )
    assert result.status_code == 200
    number = result.json()["data"]["order_no"]
    url = f"/api/v1/admin/commerce/manual-orders/{number}/transition"

    def unavailable(*args, **kwargs):
        raise ApiError(503, 50302, "合成审计故障")

    with monkeypatch.context() as patch:
        patch.setattr("app.modules.operations.routes.operations.audit", unavailable)
        assert client.post(url, headers=admin, json={"action": "confirm"}).status_code == 503
    with client.app.state.session_factory() as db:
        assert db.query(CommerceManualOrder).one().status == "awaiting_contact"
        records = db.query(Audit).filter_by(action="commerce.manual.create", detail=number).all()
        assert len(records) == 1 and records[0].actor_id == records[0].user_id
        assert db.query(Audit).filter_by(action="admin.operation.contact.create").count() == 1
    assert client.post(url, headers=admin, json={"action": "confirm"}).status_code == 200
    with client.app.state.session_factory() as db:
        assert (
            db.query(Audit).filter_by(action="admin.commerce.manual.confirm", detail=number).count()
            == 1
        )


def test_duplicate_refund_review_contacts_channel_once(client, monkeypatch):
    admin, buyer, body = paid_order(client)
    with client.app.state.session_factory() as db:
        payment(db).provider = "wechat"
        db.commit()
    number = submit(client, buyer, body)
    calls = []

    class Stub:
        def create_refund(self, order_no, refund_no, amount, total, reason):
            calls.append(refund_no)
            return payment_adapters.RefundResult(
                "wechat", refund_no, "local-1", "success", amount, {}
            )

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    results = race(lambda: approve(client, admin, number))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert calls == [number]
    with client.app.state.session_factory() as db:
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 2
