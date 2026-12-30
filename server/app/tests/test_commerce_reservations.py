from types import SimpleNamespace

import pytest

from app.models import CommerceLedger, CommerceOrder, CommercePayment, CommerceRefund
from app.models.ai import AIWalletBucket, AIWalletEvent
from app.services import payment_adapters as pa
from app.tests.test_commerce import h, login, member


def buy(client, sku="vip_monthly"):
    ah = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "sandbox"})
    if sku == "credits":
        created = client.post(
            "/api/v1/admin/commerce/products",
            headers=ah,
            json={
                "sku": sku,
                "kind": "token",
                "title": "测试额度",
                "price_cents": 1000,
                "token_units": 10000,
                "token_valid_days": 365,
            },
        )
        assert created.status_code == 200
    mh = h(member(client, ah)["access_token"])
    order = client.post(
        "/api/v1/commerce/orders",
        headers=mh,
        json={"sku": sku, "idempotency_key": "reservation-01"},
    ).json()["data"]
    path = "/api/v1/commerce/orders/" + order["order_no"]
    client.post(path + "/pay", headers=mh, json={"provider": "sandbox"})
    assert client.post(path + "/sandbox-pay", headers=mh).status_code == 200
    return ah, mh, order["order_no"]


def request(client, mh, no, **kwargs):
    return client.post(
        "/api/v1/commerce/refunds", headers=mh, json=dict(order_no=no, reason="核对退款", **kwargs)
    )


def approve(client, ah, refund_no, **kwargs):
    return client.post(
        f"/api/v1/admin/commerce/refunds/{refund_no}/review",
        headers=ah,
        json=dict(decision="approve", **kwargs),
    )


def test_partial_cannot_silently_revoke_full_benefits(client):
    _, mh, no = buy(client)
    assert request(client, mh, no, amount_cents=1).status_code == 400


def test_explicit_partial_and_final_reversal(client):
    ah, mh, no = buy(client)
    preview = client.get(f"/api/v1/commerce/orders/{no}/refund-preview", headers=mh).json()["data"]
    total = preview["remaining_units"]
    assert total >= 28 and preview["remaining_cents"] == 1900
    assert request(client, mh, no, amount_cents=500, benefit_units=total + 1).status_code == 400
    row = request(client, mh, no, amount_cents=500, benefit_units=7).json()["data"]
    assert approve(client, ah, row["refund_no"]).status_code == 409
    assert approve(client, ah, row["refund_no"], benefit_units=8).status_code == 409
    assert approve(client, ah, row["refund_no"], benefit_units=7).status_code == 200
    row = request(client, mh, no).json()["data"]
    assert row["amount_cents"] == 1400
    assert approve(client, ah, row["refund_no"]).status_code == 200
    with client.app.state.session_factory() as db:
        debits = db.query(CommerceLedger).filter_by(account="membership", direction="debit").all()
        assert sorted(x.units for x in debits) == [7, total - 7]
        assert sum(x.amount_cents for x in debits) == 1900


@pytest.mark.parametrize("outcome", ["success", "failed"])
def test_reservation_blocks_spend_until_verified(client, monkeypatch, outcome):
    ah, mh, no = buy(client, "credits")
    with client.app.state.session_factory() as db:
        order = db.query(CommerceOrder).filter_by(order_no=no).one()
        payment = db.query(CommercePayment).filter_by(order_id=order.id).one()
        payment.provider = "wechat"
        payment.provider_trade_no = "trade1"
        db.commit()
    result = request(client, mh, no)
    refund = result.json()["data"]["refund_no"]
    outbound = []

    def send(*args):
        outbound.append(args)
        raise pa.PaymentError("timeout")

    def query(rf):
        return pa.RefundResult("wechat", rf, "provider1", outcome, 1000, {})

    monkeypatch.setattr(
        pa, "adapter_for", lambda *args: SimpleNamespace(create_refund=send, query_refund=query)
    )
    assert approve(client, ah, refund).status_code == 503
    with client.app.state.session_factory() as db:
        row = db.query(CommerceRefund).filter_by(refund_no=refund).one()
        assert row.status == "processing"
        bucket = db.query(AIWalletBucket).filter_by(grant_key="commerce:" + no).one()
        assert (bucket.available, bucket.reserved) == (0, 10000)
    assert approve(client, ah, refund).status_code == 409
    assert len(outbound) == 1
    path = f"/api/v1/admin/commerce/refunds/{refund}/sync"
    assert client.post(path, headers=ah).json()["data"]["status"] == outcome
    client.post(path, headers=ah)
    with client.app.state.session_factory() as db:
        bucket = db.query(AIWalletBucket).filter_by(grant_key="commerce:" + no).one()
        assert (bucket.available, bucket.reserved) == (0 if outcome == "success" else 10000, 0)
        ledger = db.query(AIWalletEvent).filter_by(bucket_id=bucket.id).all()
        assert sum(e.available_delta for e in ledger) == bucket.available
        assert sum(e.reserved_delta for e in ledger) == 0
        assert len(ledger) == 3


def test_token_partial_hold_cannot_spend_or_release_another_reservation(client, monkeypatch):
    ah, mh, no = buy(client, "credits")
    assert client.get(f"/api/v1/commerce/orders/{no}/refund-preview", headers=ah).status_code == 404
    with client.app.state.session_factory() as db:
        order = db.query(CommerceOrder).filter_by(order_no=no).one()
        pay = db.query(CommercePayment).filter_by(order_id=order.id).one()
        pay.provider = "wechat"
        pay.provider_trade_no = "trade2"
        bucket = db.query(AIWalletBucket).filter_by(grant_key="commerce:" + no).one()
        bucket.available -= 1500
        bucket.reserved += 1500
        db.add(
            AIWalletEvent(
                bucket_id=bucket.id,
                actor_id=order.user_id,
                kind="reserve",
                available_delta=-1500,
                reserved_delta=1500,
            )
        )
        db.commit()
    refund = request(client, mh, no, amount_cents=300, benefit_units=3000).json()["data"][
        "refund_no"
    ]

    def send(*args):
        return pa.RefundResult("wechat", refund, "remote2", "processing", 300, {})

    def query(refund_no):
        return pa.RefundResult("wechat", refund_no, "remote2", "success", 300, {})

    monkeypatch.setattr(
        pa, "adapter_for", lambda *a: SimpleNamespace(create_refund=send, query_refund=query)
    )
    accepted = approve(client, ah, refund, benefit_units=3000)
    assert accepted.json()["data"]["held_units"] == 3000
    assert request(client, mh, no).status_code == 409
    assert (
        client.post(f"/api/v1/admin/commerce/refunds/{refund}/sync", headers=ah).status_code == 200
    )
    with client.app.state.session_factory() as db:
        bucket = db.query(AIWalletBucket).filter_by(grant_key="commerce:" + no).one()
        assert (bucket.available, bucket.reserved) == (5500, 1500)


def test_unfulfilled_payment_can_be_refunded_without_revoking_existing_membership(
    client, monkeypatch
):
    from app.models import User
    from app.services import commerce

    monkeypatch.setattr(commerce, "_fulfill", lambda db, order: None)
    ah, mh, no = buy(client)
    preview = client.get(f"/api/v1/commerce/orders/{no}/refund-preview", headers=mh).json()["data"]
    assert preview["remaining_units"] == 0
    row = request(client, mh, no).json()["data"]
    assert approve(client, ah, row["refund_no"]).status_code == 200
    with client.app.state.session_factory() as db:
        assert (
            db.query(CommerceLedger).filter_by(account="membership", direction="debit").count() == 0
        )
        assert db.query(User).filter_by(email="buyer@test.com").one().vip_until is None
