"""原单查单只能凭一致回执结束冻结。全部使用隔离数据库和本地渠道替身。"""

import pytest

from app.models import CommerceLedger, CommerceOrder, CommercePaymentEvent, CommerceRefund
from app.modules.ai.services import ai_wallet
from app.modules.commerce.services import payment_adapters
from app.tests.test_refund_integrity import ADMIN, REFUNDS, approve, paid_order, payment, unchanged
from app.tests.test_refund_quote import details, partial_history
from app.tests.test_refund_wallet import processing


@pytest.mark.parametrize("conflict,code", [("timeout", 503), ("mismatch", 502)])
def test_failed_refund_query_cannot_reopen_submission(client, monkeypatch, conflict, code):
    uid, url, admin = processing(client, monkeypatch, ["failed", conflict, "success"])
    factory = client.app.state.session_factory
    assert client.post(url, headers=admin).json()["data"]["status"] == "failed"
    with factory() as db:
        number = db.query(CommerceRefund).one().refund_no
        assert ai_wallet.balance(db, uid)["available"] == 100000

    assert client.post(url, headers=admin).status_code == code
    with factory() as db:
        assert db.query(CommerceRefund).one().status == "processing"
        assert ai_wallet.balance(db, uid)["refund_pending"] == 100000
    assert approve(client, admin, number).status_code == 409
    reject = client.post(ADMIN + number + "/review", headers=admin, json={"decision": "reject"})
    assert reject.status_code == 409
    assert client.post(url, headers=admin).json()["data"]["status"] == "success"
    assert client.post(url, headers=admin).status_code == 409
    with factory() as db:
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 2
        assert ai_wallet.balance(db, uid)["refund_pending"] == 0


def test_interrupted_submission_allows_success_query_only(client, monkeypatch):
    uid, url, admin = processing(client, monkeypatch, ["failed", "success"])
    factory = client.app.state.session_factory
    with factory.begin() as db:
        # 模拟请求已提交，进程未执行 finally，临时租约已过。
        record = db.query(CommercePaymentEvent).filter_by(provider="refund_wait").one()
        record.payload = ["interrupted"]
        number = record.event_id
    assert client.post(url, headers=admin).status_code == 409
    assert approve(client, admin, number).status_code == 409
    with factory() as db:
        assert ai_wallet.balance(db, uid)["refund_pending"] == 100000
        assert db.query(CommercePaymentEvent).filter_by(provider="refund_wait").one().payload == [
            "interrupted"
        ]
    assert client.post(url, headers=admin).json()["data"]["status"] == "success"
    assert client.post(url, headers=admin).status_code == 409
    with factory() as db:
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 2
        assert ai_wallet.balance(db, uid)["available"] == 0


@pytest.mark.parametrize("fault", ["abnormal", "wechat_total", "alipay_total"])
def test_conflicting_channel_result_waits_for_original_receipt(client, monkeypatch, fault):
    admin, buyer, body = paid_order(client)
    provider = "alipay" if fault == "alipay_total" else "wechat"
    with client.app.state.session_factory.begin() as db:
        paid = payment(db)
        paid.provider = provider
        trade_no = paid.provider_trade_no
    number = client.post(REFUNDS, headers=buyer, json=body).json()["data"]["refund_no"]
    calls = []

    class Stub:
        def create_refund(self, *_):
            calls.append("send")
            if provider == "alipay":
                node = {"trade_no": trade_no, "refund_fee": "19.00", "total_amount": "20.00"}
                return payment_adapters.AlipayAdapter._refund_result(
                    node, number, "success", "refund_fee"
                )
            data = {
                "out_refund_no": number,
                "refund_id": "receipt",
                "out_trade_no": body["order_no"],
                "transaction_id": trade_no,
                "status": "ABNORMAL" if fault == "abnormal" else "SUCCESS",
                "amount": {
                    "refund": 1900,
                    "currency": "CNY",
                    "total": 2000 if fault == "wechat_total" else 1900,
                },
            }
            return payment_adapters.WechatPayAdapter(None)._refund_result(data, number)

        def query_refund(self, rid):
            calls.append("query")
            channel_id = trade_no if provider == "alipay" else "receipt"
            return payment_adapters.RefundResult(provider, rid, channel_id, "success", 1900, {})

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    response = approve(client, admin, number)
    if fault == "abnormal":
        assert response.json()["data"]["status"] == "processing"
    else:
        assert response.status_code == 502
    unchanged(client, buyer)
    assert approve(client, admin, number).status_code == 409
    assert client.post(ADMIN + number + "/sync", headers=admin).is_success
    assert calls == ["send", "query"]


@pytest.mark.parametrize("fault", ["missing", "changed_trade", "changed_receipt"])
def test_partial_history_requires_consistent_original_evidence(client, fault):
    from app.modules.commerce.services import commerce

    _, buyer, body = partial_history(client)
    with client.app.state.session_factory.begin() as db:
        order = db.query(CommerceOrder).one()
        row = db.query(CommerceRefund).filter_by(refund_no="partial-0").one()
        if fault == "missing":
            row.refund_no = "RFV20261228ABCDEF01"
        else:
            if fault == "changed_trade":
                provider = "refund_submission"
                payload = commerce._original_trade(order, row, payment(db))
                payload["trade_no"] = "another-payment"
            else:
                provider = "refund_difference"
                payload = commerce._receipt(order, row, payment(db))
                payload["provider_refund_no"] = "another-receipt"
            db.add(
                CommercePaymentEvent(
                    provider=provider, event_id=row.refund_no, order_id=order.id, payload=payload
                )
            )
    assert details(client, buyer, body)["refund_quote"] == {"state": "review", "amount_cents": None}
    assert client.post(REFUNDS, headers=buyer, json=body).status_code == 409
    with client.app.state.session_factory() as db:
        assert db.query(CommerceRefund).count() == 2
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 0
