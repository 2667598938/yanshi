"""仅使用隔离订单和渠道桩。"""

from types import SimpleNamespace

from app.models import CommerceLedger, CommerceOrder, CommerceRefund
from app.models.operations import CommerceManualLedger
from app.modules.account.services import workspace
from app.modules.account.services.privileged_policy import activate
from app.modules.commerce.services import payment_adapters
from app.tests.test_operations import setup_contact
from app.tests.test_refund_integrity import (
    ADMIN,
    approve,
    h,
    headers,
    member,
    paid_order,
    payment,
    submit,
    unchanged,
)


def submit_online(client, buyer, body):
    # 在申请前准备渠道替身，之后修改已付流水应当触发差异保护。
    with client.app.state.session_factory.begin() as db:
        payment(db).provider = "wechat"
    return submit(client, buyer, body)


def rotate(client):
    state = client.app.state
    activate(
        SimpleNamespace(
            settings=state.settings.model_copy(update={"privileged_policy_revision": 2}),
            secret=state.secret,
            session_factory=state.session_factory,
        )
    )


def revoke_on_entry(client, monkeypatch):
    original = workspace.verify

    def check(*args):
        until = original(*args)
        rotate(client)
        return until

    monkeypatch.setattr(workspace, "verify", check)


def test_stale_operator_cannot_dispatch(client, monkeypatch):
    admin, buyer, body = paid_order(client)
    number = submit_online(client, buyer, body)
    sent = []

    class Stub:
        def create_refund(self, *args):
            sent.append(args)
            raise payment_adapters.PaymentError("offline")

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    revoke_on_entry(client, monkeypatch)
    result = approve(client, admin, number)
    assert not sent
    assert result.status_code == 403
    with client.app.state.session_factory() as db:
        assert db.query(CommerceRefund).one().status == "requested"
    unchanged(client, buyer)


def test_accepted_receipt_survives_operator_rotation(client, monkeypatch):
    admin, buyer, body = paid_order(client)
    number = submit_online(client, buyer, body)

    class Stub:
        def create_refund(self, *args):
            rotate(client)
            return payment_adapters.RefundResult(
                "wechat", number, "remote-refund", "success", 1900, {}
            )

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    assert approve(client, admin, number).is_success
    assert approve(client, admin, number).status_code == 403
    with client.app.state.session_factory() as db:
        assert db.query(CommerceOrder).one().refunded_cents == 1900
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 2


def test_missing_cash_blocks_refund(client):
    admin, buyer, body = paid_order(client)
    number = submit(client, buyer, body)
    with client.app.state.session_factory.begin() as db:
        db.query(CommerceLedger).filter_by(account="cash").delete()
    assert approve(client, admin, number).status_code == 409
    unchanged(client, buyer)
    row = client.get(ADMIN.rstrip("/"), headers=admin).json()["data"][0]
    assert row["ledger_evidence"] == "missing"


def test_mismatched_manual_grant_cannot_be_debited(client):
    admin = headers(client)
    buyer = h(member(client, admin)["access_token"])
    setup_contact(client, admin)
    order = client.post(
        "/api/v1/commerce/manual-orders",
        headers=buyer,
        json={"sku": "vip_monthly", "idempotency_key": "mismatch-grant"},
    ).json()["data"]
    url = f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition"

    def apply(action):
        return client.post(url, headers=admin, json={"action": action, "note": "仅核对原单"})

    assert apply("confirm").is_success and apply("fulfill").is_success
    with client.app.state.session_factory.begin() as db:
        db.query(CommerceManualLedger).filter_by(account="membership").one().units += 1
    assert apply("refund").status_code == 409
    with client.app.state.session_factory() as db:
        assert db.query(CommerceManualLedger).filter_by(direction="debit").count() == 0


def test_success_with_duplicate_credit_waits_for_reconciliation(client, monkeypatch):
    admin, buyer, body = paid_order(client)
    number = submit_online(client, buyer, body)
    calls = []

    class Stub:
        def create_refund(self, *args):
            calls.append(number)
            with client.app.state.session_factory.begin() as db:
                oid = db.query(CommerceOrder).one().id
                db.add(
                    CommerceLedger(
                        order_id=oid, account="cash", amount_cents=1900, direction="credit"
                    )
                )
            return payment_adapters.RefundResult(
                "wechat", number, "remote-refund", "success", 1900, {}
            )

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    result = approve(client, admin, number).json()["data"]
    assert result["benefit_reconciliation_pending"] and result["ledger_evidence"] == "mismatch"
    unchanged(client, buyer)
    assert client.post(ADMIN + number + "/sync", headers=admin).status_code == 409
    with client.app.state.session_factory.begin() as db:
        db.delete(db.query(CommerceLedger).order_by(CommerceLedger.id.desc()).first())
    assert client.post(ADMIN + number + "/sync", headers=admin).is_success
    assert calls == [number]


def test_stale_operator_cannot_query(client, monkeypatch):
    admin, buyer, body = paid_order(client)
    number = submit_online(client, buyer, body)
    with client.app.state.session_factory.begin() as db:
        db.query(CommerceRefund).one().status = "processing"
    called = []

    class Stub:
        def query_refund(self, *args):
            called.append(args)
            raise payment_adapters.PaymentError("offline")

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    revoke_on_entry(client, monkeypatch)
    response = client.post(ADMIN + number + "/sync", headers=admin)
    assert not called
    assert response.status_code == 403
    unchanged(client, buyer)


def test_stale_operator_cannot_change_payment_mode(client, monkeypatch):
    from app.models import Audit, Config

    admin = headers(client)
    with client.app.state.session_factory() as db:
        row = db.get(Config, "commerce_payment_mode")
        original = row.config_value if row else None
    revoke_on_entry(client, monkeypatch)
    result = client.put(
        "/api/v1/admin/commerce/config", headers=admin, json={"payment_mode": "disabled"}
    )
    assert result.status_code == 403
    with client.app.state.session_factory() as db:
        row = db.get(Config, "commerce_payment_mode")
        assert (row.config_value if row else None) == original
        assert db.query(Audit).filter_by(action="commerce.config").count() == 0


def test_query_inflight_cannot_reenter_or_retry(client, monkeypatch):
    admin, buyer, body = paid_order(client)
    number = submit_online(client, buyer, body)
    with client.app.state.session_factory.begin() as db:
        db.query(CommerceRefund).one().status = "failed"
    log = []
    url = ADMIN + number + "/sync"

    class Stub:
        def query_refund(self, rid):
            log.append(rid)
            assert log == [number]
            assert client.post(url, headers=admin).status_code == 409
            assert approve(client, admin, number).status_code == 409
            return payment_adapters.RefundResult("wechat", rid, "once", "success", 1900, {})

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    assert client.post(url, headers=admin).is_success
    assert log == [number]


def test_historical_settlement_blocks_repeat_refund(client):
    from app.models import CommercePayment

    admin, buyer, body = paid_order(client)
    number = submit(client, buyer, body)
    factory = client.app.state.session_factory
    with factory.begin() as db:
        original = db.query(CommerceRefund).one()
        db.add(
            CommerceRefund(
                refund_no="historic-partial",
                order_id=original.order_id,
                user_id=original.user_id,
                amount_cents=100,
                reason="历史部分退款",
                status="success",
            )
        )
    assert approve(client, admin, number).status_code == 409
    with factory.begin() as db:
        db.query(CommerceRefund).filter_by(refund_no="historic-partial").one().status = "rejected"
        db.add(
            CommercePayment(
                order_id=payment(db).order_id,
                provider="sandbox",
                provider_trade_no="earlier-payment",
                amount_cents=1900,
                status="refunded",
            )
        )
    assert approve(client, admin, number).status_code == 409
    unchanged(client, buyer)


def test_unverified_payment_is_not_refundable(client):
    admin, buyer, body = paid_order(client)
    number = submit(client, buyer, body)
    with client.app.state.session_factory.begin() as db:
        payment(db).verified_at = None
    assert approve(client, admin, number).status_code == 409
    unchanged(client, buyer)


def test_pending_refund_pins_original_payment(client, monkeypatch):
    admin, buyer, body = paid_order(client)
    number = submit_online(client, buyer, body)
    factory = client.app.state.session_factory
    with factory.begin() as db:
        original = payment(db).provider_trade_no
    calls = []

    class Stub:
        def create_refund(self, *args):
            calls.append("send")
            raise payment_adapters.PaymentError("timeout")

        def query_refund(self, rid):
            calls.append("query")
            return payment_adapters.RefundResult("wechat", rid, "once", "success", 1900, {})

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    assert approve(client, admin, number).status_code == 503
    with factory.begin() as db:
        payment(db).provider_trade_no = "replacement"
    url = ADMIN + number + "/sync"
    assert client.post(url, headers=admin).status_code == 409
    unchanged(client, buyer)
    assert calls == ["send"]
    with factory.begin() as db:
        payment(db).provider_trade_no = original
    assert client.post(url, headers=admin).is_success
    assert calls == ["send", "query"]


def test_receipt_during_payment_replacement_retains_original(client, monkeypatch):
    from app.models import CommercePaymentEvent

    admin, buyer, body = paid_order(client)
    number = submit_online(client, buyer, body)
    factory = client.app.state.session_factory
    with factory.begin() as db:
        original = payment(db).provider_trade_no

    class Stub:
        def create_refund(self, *args):
            with factory.begin() as db:
                payment(db).provider_trade_no = "replacement"
            return payment_adapters.RefundResult("wechat", number, "once", "success", 1900, {})

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    response = approve(client, admin, number)
    assert response.json()["data"]["benefit_reconciliation_pending"]
    unchanged(client, buyer)
    url = ADMIN + number + "/sync"
    assert client.post(url, headers=admin).status_code == 409
    with factory.begin() as db:
        event = db.query(CommercePaymentEvent).filter_by(provider="refund_difference").one()
        assert event.payload["trade_no"] == original
        payment(db).provider_trade_no = original
    assert client.post(url, headers=admin).is_success
    assert client.post(url, headers=admin).status_code == 409


def test_failed_query_cannot_reopen_inflight_submission(client, monkeypatch):
    """查单先返回失败，原请求稍后成功。中间不能驳回并用新单重发。"""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from app.tests.test_refund_integrity import REFUNDS

    admin, buyer, body = paid_order(client)
    number = submit_online(client, buyer, body)
    factory = client.app.state.session_factory
    sent, finish = Event(), Event()
    calls = []

    class Stub:
        def create_refund(self, *args):
            calls.append("submit")
            sent.set()
            assert finish.wait(15)
            return payment_adapters.RefundResult("wechat", number, "one", "success", 1900, {})

        def query_refund(self, rid):
            calls.append("query")
            return payment_adapters.RefundResult("wechat", rid, "one", "failed", 1900, {})

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    with ThreadPoolExecutor(max_workers=1) as pool:
        submitting = pool.submit(approve, client, admin, number)
        try:
            assert sent.wait(15)
            query = client.post(ADMIN + number + "/sync", headers=admin)
            reject = client.post(
                ADMIN + number + "/review", headers=admin, json={"decision": "reject"}
            )
            again = client.post(REFUNDS, headers=buyer, json=body)
        finally:
            finish.set()
        receipt = submitting.result(timeout=15)
    assert [r.status_code for r in (query, reject, again, receipt)] == [409, 409, 409, 200]
    assert calls == ["submit", "query"]
    with factory() as db:
        assert db.query(CommerceRefund).one().status == "success"
        assert db.query(CommerceOrder).one().refunded_cents == 1900
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 2


def test_failed_submission_cannot_discard_inflight_success(client, monkeypatch):
    """提交先返回失败，已在途的查询随后带回成功。"""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    admin, buyer, body = paid_order(client)
    number = submit_online(client, buyer, body)
    factory = client.app.state.session_factory
    sent, queried, finish = Event(), Event(), Event()

    class Stub:
        def create_refund(self, *args):
            sent.set()
            assert queried.wait(15)
            return payment_adapters.RefundResult("wechat", number, "one", "failed", 1900, {})

        def query_refund(self, rid):
            queried.set()
            assert finish.wait(15)
            return payment_adapters.RefundResult("wechat", rid, "one", "success", 1900, {})

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    with ThreadPoolExecutor(max_workers=2) as pool:
        submitting = pool.submit(approve, client, admin, number)
        assert sent.wait(15)
        query = pool.submit(client.post, ADMIN + number + "/sync", headers=admin)
        try:
            response = submitting.result(timeout=15)
        finally:
            finish.set()
        receipt = query.result(timeout=15)
    assert (response.status_code, receipt.status_code) == (409, 200)
    with factory() as db:
        assert db.query(CommerceRefund).one().status == "success"
        assert db.query(CommerceOrder).one().refunded_cents == 1900
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 2


def test_completed_refund_cannot_be_retried_or_overwritten(client, monkeypatch):
    from app.time import utcnow

    admin, buyer, body = paid_order(client)
    number = submit_online(client, buyer, body)
    factory = client.app.state.session_factory
    completed = utcnow()
    with factory.begin() as db:
        row = db.query(CommerceRefund).one()
        row.status, row.completed_at = "failed", completed
    calls = []

    class Stub:
        def create_refund(self, *args):
            calls.append("submit")
            return payment_adapters.RefundResult("wechat", number, "one", "success", 1900, {})

        def query_refund(self, rid):
            calls.append("query")
            return payment_adapters.RefundResult("wechat", rid, "one", "failed", 1900, {})

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    query = client.post(ADMIN + number + "/sync", headers=admin)
    result = approve(client, admin, number)
    assert not calls
    assert query.status_code == result.status_code == 409
    assert (
        client.post(
            ADMIN + number + "/review", headers=admin, json={"decision": "reject"}
        ).status_code
        == 409
    )
    with factory() as db:
        row = db.query(CommerceRefund).one()
        assert row.status == "failed" and row.completed_at == completed
    unchanged(client, buyer)


def test_request_pins_trade_before_first_approval(client, monkeypatch):
    admin, buyer, body = paid_order(client)
    factory = client.app.state.session_factory
    with factory.begin() as db:
        payment(db).provider = "wechat"
        original = payment(db).provider_trade_no
    number = submit(client, buyer, body)
    sent = []

    class Stub:
        def create_refund(self, *args):
            sent.append(args)
            return payment_adapters.RefundResult("wechat", number, "one", "success", 1900, {})

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    with factory.begin() as db:
        payment(db).provider_trade_no = "changed-before-review"
    assert approve(client, admin, number).status_code == 409
    unchanged(client, buyer)
    with factory.begin() as db:
        payment(db).provider_trade_no = original
        payment(db).provider = "sandbox"
    assert approve(client, admin, number).status_code == 409
    assert not sent
    unchanged(client, buyer)
    with factory.begin() as db:
        payment(db).provider = "wechat"
    assert approve(client, admin, number).is_success
    assert len(sent) == 1


def test_existing_refund_does_not_invent_request_event(client):
    from app.models import CommercePaymentEvent

    admin, buyer, body = paid_order(client)
    number = submit(client, buyer, body)
    factory = client.app.state.session_factory
    with factory.begin() as db:
        history = db.query(CommercePaymentEvent).filter_by(
            provider="refund_request", event_id=number
        )
        assert history.delete() == 1
    assert approve(client, admin, number).status_code == 409
    with factory.begin() as db:
        # 已上线前缀只可能是 RF 加日期和随机十六进制后缀。
        legacy = "RF20261212ABCDEF01"
        db.query(CommerceRefund).one().refund_no = legacy
    assert approve(client, admin, legacy).is_success
    with factory() as db:
        assert db.query(CommerceRefund).one().status == "success"
        assert db.query(CommercePaymentEvent).filter_by(provider="refund_request").count() == 0


def test_expired_transient_leases_cannot_discard_success(client, monkeypatch):
    import time

    from app.infra.services import persistent_transient

    # 保持渠道调用在途，推进共享存储时钟到 120 秒租约之后。
    store = persistent_transient.PersistentTransientStore
    acquire = store.set_once

    def short_lease(self, key, owner, ttl):
        result = acquire(self, key, owner, ttl)
        if key.startswith("refund-review:") and result:
            monkeypatch.setattr(
                persistent_transient, "time", SimpleNamespace(time=lambda: time.time() + 121)
            )
        return result

    monkeypatch.setattr(store, "set_once", short_lease)
    test_failed_query_cannot_reopen_inflight_submission(client, monkeypatch)
