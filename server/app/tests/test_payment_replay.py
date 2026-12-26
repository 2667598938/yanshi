"""Synthetic verified payment events. Never contact a merchant."""

import pytest
from sqlalchemy import func, select

from app.errors import ApiError
from app.models import CommerceLedger, CommerceOrder, CommercePayment, CommercePaymentEvent
from app.modules.commerce.services import commerce
from app.tests.test_commerce import h, member
from app.tests.test_group_v1 import headers


def orders(client):
    admin = headers(client)
    buyer = h(member(client, admin)["access_token"])
    assert (
        client.put(
            "/api/v1/admin/commerce/config", headers=admin, json={"payment_mode": "sandbox"}
        ).status_code
        == 200
    )
    result = []
    for key in ("first-order", "second-order"):
        response = client.post(
            "/api/v1/commerce/orders",
            headers=buyer,
            json={"sku": "vip_monthly", "idempotency_key": key},
        )
        assert response.status_code == 200
        result.append(response.json()["data"]["order_no"])
    return result


def event(order_no):
    return dict(
        provider="wechat",
        provider_trade_no="trade-1",
        event_id="event-1",
        order_no=order_no,
        amount_cents=1900,
        currency="CNY",
        payload={},
    )


def test_success_replay_checks_payment_before_retrying_fulfillment(client, monkeypatch):
    first, second = orders(client)
    settings = client.app.state.settings
    factory = client.app.state.session_factory
    original = event(first)

    def interrupt(*args):
        raise RuntimeError("interrupted after payment")

    with monkeypatch.context() as patch, factory() as db:
        patch.setattr(commerce, "_fulfill", interrupt)
        with pytest.raises(RuntimeError, match="interrupted"):
            commerce.mark_paid(db, settings, **original)

    for change, code in [
        ({"order_no": second}, 409),
        ({"amount_cents": 1899}, 400),
        ({"currency": "USD"}, 400),
        ({"provider_trade_no": "different"}, 409),
        ({"event_id": "new", "provider_trade_no": "different"}, 409),
        ({"event_id": "new", "provider": "alipay"}, 409),
    ]:
        with factory() as db, pytest.raises(ApiError) as error:
            commerce.mark_paid(db, settings, **(original | change))
        assert error.value.status == code
    with factory() as db:
        assert db.scalar(select(func.count(CommerceLedger.id))) == 0
        assert (
            db.scalar(select(CommerceOrder.payment_status).where(CommerceOrder.order_no == second))
            == "pending"
        )
    for key in ("event-1", "event-2", "event-1"):
        with factory() as db:
            result = commerce.mark_paid(db, settings, **dict(original, event_id=key))
            assert result.fulfillment_status == "done"
    with factory() as db:
        assert db.scalar(select(func.count(CommercePaymentEvent.id))) == 2
        assert db.scalar(select(func.count(CommercePayment.id))) == 1
        assert db.scalar(select(func.count(CommerceLedger.id))) == 2


def test_payment_cannot_replace_a_mismatched_pending_amount(client):
    first, _ = orders(client)
    factory = client.app.state.session_factory
    with factory.begin() as db:
        order = db.scalar(select(CommerceOrder).where(CommerceOrder.order_no == first))
        db.add(
            CommercePayment(
                order_id=order.id,
                provider="wechat",
                provider_trade_no=first,
                amount_cents=1901,
                currency="CNY",
                status="pending",
            )
        )
    with factory() as db, pytest.raises(ApiError) as error:
        commerce.mark_paid(db, client.app.state.settings, **event(first))
    assert error.value.status == 409
    with factory() as db:
        assert db.scalar(select(CommercePayment.status)) == "pending"
        assert db.scalar(select(func.count(CommercePaymentEvent.id))) == 0


def test_repeat_payment_start_reuses_pending_trade(client, monkeypatch):
    from datetime import timedelta

    from app.modules.commerce.services.payment_adapters import PaymentError, PaymentIntent
    from app.tests.conftest import login

    first, _ = orders(client)
    buyer = h(login(client, "buyer@test.com", "Friend2028")["access_token"])
    path = f"/api/v1/commerce/orders/{first}/pay"
    settings = client.app.state.settings
    for key, value in dict(
        commerce_online_enabled=True,
        alipay_app_id="synthetic",
        alipay_private_key="fixture",
        alipay_public_key="fixture",
    ).items():
        monkeypatch.setattr(settings, key, value)
    calls = []

    class Stub:
        def create_page(self, number, amount, title):
            calls.append((number, amount))
            if len(calls) == 2:
                raise PaymentError("fixture")
            return PaymentIntent("alipay", number, "https://example.invalid/" + str(len(calls)), {})

    monkeypatch.setattr(commerce.payment_adapters, "adapter_for", lambda *_: Stub())
    admin = headers(client)

    def mode(value):
        assert (
            client.put(
                "/api/v1/admin/commerce/config", headers=admin, json={"payment_mode": value}
            ).status_code
            == 200
        )

    def start(actor):
        return client.post(path, headers=actor, json={"provider": "alipay"})

    mode("alipay")
    assert start(admin).status_code == 404
    now = commerce.utcnow()
    monkeypatch.setattr(commerce, "utcnow", lambda: now)
    original = start(buyer).json()["data"]
    assert original["expires_in"] == 900
    now += timedelta(seconds=60)
    retry = start(buyer)
    assert retry.status_code == 200, retry.text
    assert retry.json()["data"] == dict(original, expires_in=840)
    assert calls == [(first, 1900)]
    mode("sandbox")
    assert client.post(path, headers=buyer, json={"provider": "sandbox"}).status_code == 409
    mode("alipay")
    now += timedelta(seconds=840)
    assert start(buyer).status_code == 503
    renewed = start(buyer).json()["data"]
    assert renewed["payment_url"].endswith("/3") and renewed["expires_in"] == 900
    assert start(buyer).json()["data"] == renewed
    assert calls == [(first, 1900)] * 3
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count(CommercePayment.id))) == 1
        assert db.scalar(select(CommercePayment.status)) == "pending"
        assert not db.scalar(select(func.count(CommerceLedger.id)))


def test_start_payment_audit_and_concurrent_retry(client, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from app.tests.conftest import login

    first, _ = orders(client)
    buyer = h(login(client, "buyer@test.com", "Friend2028")["access_token"])
    path = f"/api/v1/commerce/orders/{first}/pay"
    factory = client.app.state.session_factory
    gate = Barrier(2)

    def unavailable(*args, **kwargs):
        raise ApiError(503, 50302, "合成审计故障")

    with monkeypatch.context() as patch:
        patch.setattr("app.modules.commerce.routes.commerce.audit", unavailable)
        assert client.post(path, headers=buyer, json={"provider": "sandbox"}).status_code == 503
    with factory() as db:
        assert db.scalar(select(func.count(CommercePayment.id))) == 0
        assert (
            db.scalar(select(CommerceOrder.payment_status).where(CommerceOrder.order_no == first))
            == "pending"
        )

    def start(_):
        gate.wait(timeout=10)
        response = client.post(path, headers=buyer, json={"provider": "sandbox"})
        assert response.status_code == 200
        return response.json()["data"]["provider_trade_no"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert len(set(pool.map(start, range(2)))) == 1
    with factory() as db:
        assert db.scalar(select(func.count(CommercePayment.id))) == 1
