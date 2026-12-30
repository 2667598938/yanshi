"""从选券到提交。同一商品的人工和在线订单共享限制。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import select

from app.models import CommerceProduct, MarketingCoupon
from app.tests.test_order_coupons import coupon_status, discount_coupon, h, login, member

BASE = "/api/v1/commerce/"
ADMIN = "/api/v1/admin/commerce/"
SKU = "vip_monthly"


def accounts(client, mode):
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    user = h(member(client, admin, "checkout@test.com")["access_token"])
    assert client.put(ADMIN + "config", headers=admin, json={"payment_mode": mode}).is_success
    return admin, user


@pytest.mark.parametrize("mode,route", [("manual", "manual-orders"), ("sandbox", "orders")])
def test_quote_and_confirm(client, mode, route):
    admin, user = accounts(client, mode)
    code = discount_coupon(client, admin, user, "checkout_discount")
    payload = dict(sku=SKU, coupon_code=code.lower())
    assert client.post(BASE + "quotes", headers=admin, json=payload).status_code == 404
    quote = client.post(BASE + "quotes", headers=user, json=payload).json()["data"]
    terms = quote["confirmation"]
    assert terms["price_cents"] == 1900 and terms["discount_cents"] == 380
    assert terms["amount_cents"] == 1520 and terms["payment_mode"] == mode
    assert coupon_status(client, user, code)["status"] == "active"
    assert not client.get(BASE + route, headers=user).json()["data"]
    order = dict(payload, idempotency_key="checkout-first", confirmation=terms)
    for change in ({"amount_cents": 1}, {"version": 2}, {"coupon_code": ""}):
        assert (
            client.post(
                BASE + route, headers=user, json={**order, "confirmation": terms | change}
            ).status_code
            == 409
        )
    assert coupon_status(client, user, code)["status"] == "active"
    first = client.post(BASE + route, headers=user, json=order).json()["data"]
    assert first["amount_cents"] == 1520
    assert coupon_status(client, user, code)["status"] == "locked"
    client.put(
        ADMIN + "config",
        headers=admin,
        json={"payment_mode": "sandbox" if mode == "manual" else "manual"},
    )
    assert (
        client.post(BASE + route, headers=user, json=order).json()["data"]["order_no"]
        == first["order_no"]
    )
    assert (
        client.post(BASE + route, headers=user, json=order | {"coupon_code": ""}).status_code == 409
    )
    other = "manual-orders" if mode == "sandbox" else "orders"
    assert client.post(BASE + other, headers=user, json=order).status_code == 409


def test_quote_rechecks_product_and_channel(client):
    admin, user = accounts(client, "sandbox")
    body = {"sku": SKU}

    def quote():
        return client.post(BASE + "quotes", headers=user, json=body)

    terms = quote().json()["data"]["confirmation"]
    order = dict(body, idempotency_key="changed-1", confirmation=terms)
    assert client.patch(ADMIN + "products/" + SKU, headers=admin, json={"days": 22}).is_success
    assert client.post(BASE + "orders", headers=user, json=order).status_code == 409
    order["confirmation"] = quote().json()["data"]["confirmation"]
    client.put(ADMIN + "config", headers=admin, json={"payment_mode": "manual"})
    assert client.post(BASE + "manual-orders", headers=user, json=order).status_code == 409
    client.put(ADMIN + "config", headers=admin, json={"payment_mode": "disabled"})
    assert quote().status_code == 403
    client.put(ADMIN + "config", headers=admin, json={"payment_mode": "sandbox"})
    for field, code in [({"audience": "existing_user"}, 403), ({"active": False}, 404)]:
        assert client.patch(ADMIN + "products/" + SKU, headers=admin, json=field).is_success
        assert quote().status_code == code
        assert client.post(BASE + "orders", headers=user, json=order).status_code == code


def test_quote_does_not_release_expired_lock(client):
    from datetime import timedelta

    from app.time import utcnow

    admin, user = accounts(client, "sandbox")
    code = discount_coupon(client, admin, user, "checkout_expired")
    with client.app.state.session_factory() as db:
        row = db.scalar(select(MarketingCoupon).where(MarketingCoupon.code == code))
        row.status = "locked"
        row.locked_until = utcnow() - timedelta(minutes=1)
        row.locked_ref = "old"
        db.commit()
    assert client.post(
        BASE + "quotes", headers=user, json=dict(sku=SKU, coupon_code=code)
    ).is_success
    with client.app.state.session_factory() as db:
        assert (
            db.scalar(select(MarketingCoupon).where(MarketingCoupon.code == code)).locked_ref
            == "old"
        )


@pytest.mark.parametrize("mode,route", [("manual", "manual-orders"), ("sandbox", "orders")])
def test_concurrent_limit_and_shared_counts(client, mode, route):
    admin, user = accounts(client, mode)
    assert client.patch(
        ADMIN + "products/" + SKU, headers=admin, json={"purchase_limit_per_user": 1}
    ).is_success
    barrier = Barrier(2)

    def submit(key):
        barrier.wait(timeout=10)
        return client.post(BASE + route, headers=user, json=dict(sku=SKU, idempotency_key=key))

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(submit, ["parallel-1", "parallel-2"]))
    assert sorted(r.status_code for r in results) == [200, 409]
    number = next(r for r in results if r.is_success).json()["data"]["order_no"]
    client.put(
        ADMIN + "config",
        headers=admin,
        json={"payment_mode": "manual" if mode == "sandbox" else "sandbox"},
    )
    other = "manual-orders" if mode == "sandbox" else "orders"
    payload = dict(sku=SKU, idempotency_key="second-channel")
    assert client.post(BASE + "quotes", headers=user, json={"sku": SKU}).status_code == 409
    assert client.post(BASE + other, headers=user, json=payload).status_code == 409
    assert client.post(BASE + route + "/" + number + "/cancel", headers=user).is_success
    assert client.post(BASE + other, headers=user, json=payload).is_success
