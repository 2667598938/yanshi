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
