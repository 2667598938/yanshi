"""P05 / C15-03 原权益保护及退款结果未知时只查原单。全程模拟供应商。"""

from datetime import timedelta

from app.models import CommerceLedger, CommerceOrder, CommerceRefund, User
from app.models.operations import CommerceManualLedger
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
)
from app.time import utcnow


def test_online_refund_does_not_debit_replaced_period(client):
    admin, buyer, body = paid_order(client)
    number = submit(client, buyer, body)
    later = utcnow() + timedelta(days=90)
    with client.app.state.session_factory.begin() as db:
        user = db.get(User, db.query(CommerceOrder).one().user_id)
        user.vip_until = later
    result = approve(client, admin, number)
    with client.app.state.session_factory() as db:
        assert db.get(User, db.query(CommerceOrder).one().user_id).vip_until == later
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 0
        assert db.query(CommerceRefund).one().status == "requested"
    assert result.status_code == 409


def test_manual_refund_does_not_debit_replaced_period(client):
    admin = headers(client)
    account = member(client, admin)
    buyer = h(account["access_token"])
    setup_contact(client, admin)
    order = client.post(
        "/api/v1/commerce/manual-orders",
        headers=buyer,
        json={"sku": "vip_monthly", "idempotency_key": "period-check"},
    ).json()["data"]
    url = f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition"

    def transition(action):
        return client.post(url, headers=admin, json={"action": action, "note": "隔离会员期核对"})

    assert transition("confirm").is_success
    assert transition("fulfill").is_success
    later = utcnow() + timedelta(days=7)
    with client.app.state.session_factory.begin() as db:
        db.get(User, account["user"]["id"]).vip_until = later
    result = transition("refund")
    with client.app.state.session_factory() as db:
        assert db.get(User, account["user"]["id"]).vip_until == later
        assert db.query(CommerceManualLedger).filter_by(direction="debit").count() == 0
    assert result.status_code == 409


def test_unknown_refund_queries_without_resubmission(client, monkeypatch):
    admin, buyer, body = paid_order(client)
    with client.app.state.session_factory.begin() as db:
        payment(db).provider = "wechat"
    number = submit(client, buyer, body)
    log = []

    class Offline:
        def create_refund(self, *args):
            log.append("send")
            raise payment_adapters.PaymentError("synthetic timeout")

        def query_refund(self, rid):
            log.append("query")
            assert rid == number
            return payment_adapters.RefundResult(
                "wechat", number, "remote-once", "success", 1900, {}
            )

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Offline())
    assert approve(client, admin, number).status_code == 503
    assert approve(client, admin, number).status_code == 409
    assert client.post(ADMIN + number + "/sync", headers=admin).is_success
    assert log == ["send", "query"]
    with client.app.state.session_factory() as db:
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 2
        assert db.query(CommerceOrder).one().refunded_cents == 1900


def test_refund_order_chain_rolls_back_only_latest_period(client):
    from app.models.commerce import MembershipTerm
    from app.tests.test_commerce import _make_paid_sandbox_membership

    admin, buyer, body = paid_order(client)
    first = submit(client, buyer, body)
    later = _make_paid_sandbox_membership(client, admin, buyer, "second-purchase")
    second = submit(client, buyer, {**body, "order_no": later["order_no"]})
    assert approve(client, admin, first).status_code == 409
    assert approve(client, admin, second).is_success
    assert approve(client, admin, second).status_code == 409
    with client.app.state.session_factory() as db:
        term = db.get(MembershipTerm, ("online", body["order_no"]))
        assert term.reversed_at is None and db.get(User, term.user_id).vip_until == term.ends_at
    assert approve(client, admin, first).is_success
    with client.app.state.session_factory() as db:
        assert db.query(MembershipTerm).filter_by(reversed_at=None).count() == 0
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 4


def test_confirmed_refund_waits_for_original_term(client, monkeypatch):
    """COM-D11-R05 / COM12-T59。渠道已退款，本地会员期在查单前改变。"""
    from app.models import CommercePaymentEvent
    from app.tests.test_refund_integrity import race

    admin, buyer, body = paid_order(client)
    factory = client.app.state.session_factory
    with factory.begin() as db:
        payment(db).provider = "wechat"
        uid = db.query(CommerceOrder).one().user_id
        original = db.get(User, uid).vip_until
    number = submit(client, buyer, body)
    calls = []

    class Pending:
        def create_refund(self, *args):
            calls.append("send")
            return payment_adapters.RefundResult("wechat", number, "ref-1", "processing", 1900, {})

        def query_refund(self, rid):
            calls.append("query")
            assert rid == number
            return payment_adapters.RefundResult("wechat", rid, "ref-1", "success", 1900, {})

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Pending())
    assert approve(client, admin, number).json()["data"]["status"] == "processing"
    later = original + timedelta(days=30)
    with factory.begin() as db:
        db.get(User, uid).vip_until = later
    url = ADMIN + number + "/sync"
    queue = ADMIN[:-1] + "?differences_only=true"
    finance = "/api/v1/admin/commerce/finance"
    assert client.post(url, headers=buyer).status_code == 403
    assert client.get(queue, headers=buyer).status_code == 403
    result = client.post(url, headers=admin)
    assert result.status_code == 200
    item = result.json()["data"]
    assert item["status"] == "processing" and item["benefit_reconciliation_pending"]
    assert item["provider_refund_no"] == "ref-1"
    assert client.get(queue, headers=admin).json()["data"] == [item]
    assert client.get(queue + f"&before_id={item['cursor']}", headers=admin).json()["data"] == []
    own = client.get("/api/v1/commerce/orders/" + body["order_no"], headers=buyer)
    receipt = own.json()["data"]["refunds"][0]
    assert receipt["benefit_reconciliation_pending"] and "cursor" not in receipt
    assert approve(client, admin, number).status_code == 409
    assert client.post(url, headers=admin).status_code == 409
    summary = client.get(finance, headers=admin).json()["data"]
    assert summary["pending_reconciliation_cents"] == summary["refunded_cents"] == 1900
    assert summary["net_cents"] == 0
    with factory.begin() as db:
        assert db.get(User, uid).vip_until == later
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 0
        assert db.query(CommercePaymentEvent).filter_by(provider="refund_difference").count() == 1
        db.get(User, uid).vip_until = original
        trade = payment(db).provider_trade_no
        payment(db).provider_trade_no = "unrelated"
    assert client.post(url, headers=admin).status_code == 409
    with factory.begin() as db:
        payment(db).provider_trade_no = trade
    results = race(lambda: client.post(url, headers=admin))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert calls == ["send", "query"]
    assert client.get(queue, headers=admin).json()["data"] == []
    summary = client.get(finance, headers=admin).json()["data"]
    assert summary["pending_reconciliation_cents"] == 0
    assert summary["refunded_cents"] == 1900 and summary["net_cents"] == 0
    with factory() as db:
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 2
        assert db.query(CommerceRefund).one().status == "success"
        assert db.query(CommercePaymentEvent).filter_by(provider="refund_difference").count() == 1


def test_filter_unconfirmed_refunds_by_wait(client):
    admin, buyer, body = paid_order(client)
    number = submit(client, buyer, body)
    url = ADMIN[:-1] + "?waiting_days=7"

    def pending():
        return client.get(url, headers=admin).json()["data"]

    assert pending() == []
    with client.app.state.session_factory.begin() as db:
        row = db.query(CommerceRefund).one()
        row.status = "processing"
        row.reviewed_at = utcnow() - timedelta(days=8)
        row.created_at = row.reviewed_at - timedelta(days=1)
    (row,) = pending()
    assert row["refund_no"] == number and not row["benefit_reconciliation_pending"]
    assert client.get(url + "&before_id=" + str(row["cursor"]), headers=admin).json()["data"] == []
    assert client.get(url, headers=buyer).status_code == 403
    assert approve(client, admin, number).status_code == 409


def test_late_reply_cannot_reopen_confirmed_refund(client, monkeypatch):
    """原申请返回前，另一个连接已查到成功并登记历史会员期差异。"""
    from app.models.commerce import MembershipTerm

    admin, buyer, body = paid_order(client)
    factory = client.app.state.session_factory
    with factory.begin() as db:
        payment(db).provider = "wechat"
    number = submit(client, buyer, body)
    calls = []

    class Delayed:
        def create_refund(self, *_):
            calls.append("submit")
            with factory.begin() as db:
                db.query(MembershipTerm).delete()
            checked = client.post(ADMIN + number + "/sync", headers=admin)
            assert checked.json()["data"]["benefit_reconciliation_pending"]
            return payment_adapters.RefundResult("wechat", number, "confirmed", "failed", 1900, {})

        def query_refund(self, rid):
            calls.append("query")
            return payment_adapters.RefundResult("wechat", rid, "confirmed", "success", 1900, {})

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Delayed())
    reply = approve(client, admin, number)
    assert reply.status_code == 409
    assert approve(client, admin, number).status_code == 409
    with factory() as db:
        assert db.query(CommerceRefund).one().status == "processing"
        assert not db.query(CommerceLedger).filter_by(direction="debit").count()
    assert calls == ["submit", "query"]
    summary = client.get("/api/v1/admin/commerce/finance", headers=admin).json()["data"]
    assert summary["pending_reconciliation_cents"] == 1900
    assert summary["net_cents"] == 0


def test_long_wait_and_unattributed_period_are_separate(client):
    from app.models.commerce import MembershipTerm

    admin, buyer, body = paid_order(client)
    submit(client, buyer, body)
    with client.app.state.session_factory.begin() as db:
        db.query(MembershipTerm).delete()
        row = db.query(CommerceRefund).one()
        row.status = "processing"
        row.reviewed_at = utcnow() - timedelta(days=90)
    finance = "/api/v1/admin/commerce/finance"
    assert client.get(finance, headers=buyer).status_code == 403
    summary = client.get(finance, headers=admin).json()["data"]
    assert summary["unconfirmed_over_7_days"] == {"count": 1, "amount_cents": 1900}
    assert summary["net_cents"] == 1900 and summary["refunded_cents"] == 0
    (item,) = client.get(ADMIN[:-1] + "?waiting_days=7", headers=admin).json()["data"]
    assert item["membership_evidence"] == "missing"
    assert not item["benefit_reconciliation_pending"]
    with client.app.state.session_factory() as db:
        assert db.query(CommerceOrder).one().status == "fulfilled"
        assert db.query(MembershipTerm).count() == 0


def test_order_detail_hides_misbound_refund(client):
    admin, buyer, body = paid_order(client)
    number = submit(client, buyer, body)
    with client.app.state.session_factory.begin() as db:
        row = db.query(CommerceRefund).one()
        row.user_id = 1
        row.reason = "属于另一账号的隐私"
    detail = client.get("/api/v1/commerce/orders/" + body["order_no"], headers=buyer)
    assert detail.is_success and detail.json()["data"]["refunds"] == []
    assert "属于另一账号的隐私" not in detail.text
    assert approve(client, admin, number).status_code == 409
    assert (
        client.get(ADMIN[:-1], headers=admin).json()["data"][0]["membership_evidence"] == "mismatch"
    )


def test_reconciliation_totals_share_one_refund_read(client):
    """确认差异转为已结算时，不允许汇总读到两个不同版本。"""
    from sqlalchemy import event

    admin, buyer, body = paid_order(client)
    number = submit(client, buyer, body)
    assert approve(client, admin, number).is_success
    queries = []

    def watch(_conn, _cursor, statement, *_args):
        if "FROM commerce_refunds" in statement:
            queries.append(statement)

    engine = client.app.state.engine
    event.listen(engine, "before_cursor_execute", watch)
    try:
        summary = client.get("/api/v1/admin/commerce/finance", headers=admin).json()["data"]
    finally:
        event.remove(engine, "before_cursor_execute", watch)
    assert summary["refunded_cents"] == 1900 and summary["net_cents"] == 0
    assert len(queries) == 1
