"""丢响应、并发取消和优惠到期场景，仅用临时库与模拟渠道。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import CommerceOrder, CommercePayment, MarketingCoupon
from app.services import payment_adapters
from app.tests.test_checkout import ADMIN, BASE, SKU, accounts
from app.tests.test_operations import manual_action
from app.tests.test_order_coupons import coupon_status, discount_coupon
from app.time import utcnow


def setup(client, mode="sandbox"):
    admin, user = accounts(client, mode)
    code = discount_coupon(client, admin, user, "recovery_20")
    url = BASE + ("manual-orders" if mode == "manual" else "orders")
    body = dict(sku=SKU, coupon_code=code, idempotency_key="recovery-first")
    order = client.post(url, headers=user, json=body).json()["data"]
    return admin, user, code, url + "/" + order["order_no"]


def age_lock(client, code):
    with client.app.state.session_factory() as db:
        ticket = db.scalar(select(MarketingCoupon).where(MarketingCoupon.code == code))
        ticket.locked_until = utcnow() - timedelta(seconds=1)
        db.commit()


def test_expired_order_cannot_use_relocked_discount(client):
    admin, user, code, url = setup(client)
    age_lock(client, code)
    assert client.get(url, headers=user).json()["data"]["coupon_expired"]
    assert client.post(url + "/pay", headers=user, json={"provider": "sandbox"}).status_code == 409
    new = client.post(
        BASE + "orders",
        headers=user,
        json=dict(sku=SKU, coupon_code=code, idempotency_key="recovery-new"),
    ).json()["data"]
    assert client.post(url + "/sandbox-pay", headers=user).status_code == 409
    assert client.post(url + "/cancel", headers=user).is_success
    ticket = coupon_status(client, user, code)
    assert ticket["locked_ref"] == new["order_no"]
    assert (
        client.post(
            f"/api/v1/admin/marketing/coupons/{ticket['id']}/revoke", headers=admin
        ).status_code
        == 409
    )
    assert client.post(BASE + "orders/" + new["order_no"] + "/sandbox-pay", headers=user).is_success
    assert coupon_status(client, user, code)["status"] == "used"


def test_processing_keeps_legacy_coupon_and_payment(client):
    _, user, code, url = setup(client)

    def pay():
        return client.post(url + "/pay", headers=user, json={"provider": "sandbox"}).json()["data"]

    first = pay()
    assert coupon_status(client, user, code)["locked_until"] is None
    age_lock(client, code)
    assert coupon_status(client, user, code)["status"] == "locked"
    assert (
        client.post(BASE + "quotes", headers=user, json=dict(sku=SKU, coupon_code=code)).status_code
        == 409
    )
    assert pay()["provider_trade_no"] == first["provider_trade_no"]
    assert len(client.get(url, headers=user).json()["data"]["payments"]) == 1
    assert client.post(url + "/sandbox-pay", headers=user).is_success
    assert coupon_status(client, user, code)["status"] == "used"


def test_manual_confirmation_and_cancel_serialize(client):
    admin, user, code, url = setup(client, "manual")
    transition = url.replace(BASE, ADMIN) + "/transition"
    evidence = manual_action(client.get(url, headers=user).json()["data"])
    barrier = Barrier(2)

    def compete(cancel):
        barrier.wait(timeout=10)
        if cancel:
            return client.post(url + "/cancel", headers=user)
        return client.post(transition, headers=admin, json=evidence)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(compete, [True, False]))
    assert sorted(r.status_code for r in results) == [200, 409]
    status = client.get(url, headers=user).json()["data"]["status"]
    assert status in {"cancelled", "confirmed"}
    assert coupon_status(client, user, code)["status"] == (
        "active" if status == "cancelled" else "locked"
    )


def test_manual_timeout_before_or_after_confirmation(client):
    admin, user, code, url = setup(client, "manual")
    age_lock(client, code)
    assert client.get(url, headers=user).json()["data"]["coupon_expired"]
    assert client.post(url + "/contacted", headers=user).status_code == 409
    assert (
        client.post(
            url.replace(BASE, ADMIN) + "/transition",
            headers=admin,
            json=manual_action(client.get(url, headers=user).json()["data"]),
        ).status_code
        == 409
    )
    assert client.post(url + "/cancel", headers=user).is_success
    new = client.post(
        BASE + "manual-orders",
        headers=user,
        json=dict(sku=SKU, coupon_code=code, idempotency_key="another-manual"),
    ).json()["data"]
    transition = ADMIN + "manual-orders/" + new["order_no"] + "/transition"
    assert client.post(transition, headers=admin, json=manual_action(new)).is_success
    age_lock(client, code)
    assert coupon_status(client, user, code)["status"] == "locked"
    assert client.post(transition, headers=admin, json={"action": "fulfill"}).is_success
    assert coupon_status(client, user, code)["status"] == "used"


@pytest.mark.parametrize("timeout", [True, False])
def test_external_payment_started_once_even_when_response_lost(client, monkeypatch, timeout):
    admin, user, code, url = setup(client)
    calls = []

    def fake(no, amount, title):
        calls.append(no)
        if timeout:
            raise payment_adapters.PaymentError("unknown")
        return SimpleNamespace(trade_no=no, payment_url="weixin://example")

    monkeypatch.setattr(
        payment_adapters, "adapter_for", lambda *_: SimpleNamespace(create_native=fake)
    )
    settings = client.app.state.settings
    for name in (
        "mch_id",
        "app_id",
        "api_v3_key",
        "cert_serial",
        "private_key",
        "platform_public_key",
    ):
        monkeypatch.setattr(settings, "wechat_pay_" + name, "x" * 32)
    monkeypatch.setattr(settings, "commerce_online_enabled", True)
    assert client.put(ADMIN + "config", headers=admin, json={"payment_mode": "wechat"}).is_success

    def pay():
        return client.post(url + "/pay", headers=user, json={"provider": "wechat"})

    assert pay().status_code == (503 if timeout else 200)
    assert pay().status_code == (409 if timeout else 200)
    assert len(calls) == 1
    with client.app.state.session_factory() as db:
        order = db.scalar(select(CommerceOrder))
        assert order.payment_status == "processing"
        payment = db.scalars(select(CommercePayment)).one()
        assert payment.provider_trade_no == order.order_no
        payment.created_at = utcnow() - timedelta(hours=1)
        db.commit()
    assert pay().status_code == 409 and len(calls) == 1
    assert client.post(url + "/cancel", headers=user).status_code == 409
    assert coupon_status(client, user, code)["locked_until"] is None
    client.put(ADMIN + "config", headers=admin, json={"payment_mode": "sandbox"})
    assert client.post(url + "/sandbox-pay", headers=user).status_code == 409


def test_concurrent_manual_delivery_grants_once_and_saves_audit(client):
    from app.models import Audit
    from app.models.operations import CommerceManualLedger

    admin, user, code, url = setup(client, "manual")
    transition = url.replace(BASE, ADMIN) + "/transition"
    evidence = manual_action(client.get(url, headers=user).json()["data"])
    assert client.post(transition, headers=admin, json=evidence).is_success
    barrier = Barrier(2)

    def complete(_):
        barrier.wait(timeout=10)
        return client.post(transition, headers=admin, json={"action": "fulfill"})

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(complete, range(2)))
    assert all(r.is_success for r in results)
    assert coupon_status(client, user, code)["status"] == "used"
    with client.app.state.session_factory() as db:
        assert sorted(db.scalars(select(CommerceManualLedger.account))) == ["cash", "membership"]
        assert db.scalar(
            select(Audit.id).where(
                Audit.action == "admin.commerce.manual.confirm", Audit.detail == url.split("/")[-1]
            )
        )
