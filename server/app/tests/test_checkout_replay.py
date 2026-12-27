"""丢失首个响应后，重试需找回本次领取或同一报价的订单。"""

import pytest

from app.models import CommerceManualOrder, CommerceOrder, MarketingClaim, MarketingEvent
from app.tests.test_group_v1 import headers
from app.tests.test_marketing import create_campaign, publish
from app.tests.test_order_coupons import coupon_status, discount_coupon
from app.tests.test_release_commerce import ADMIN, MANUAL, MODE, ORDERS, ROOT, buyer, order


def test_claim_retry_after_pause(client):
    admin = headers(client)
    owner = buyer(client, admin)
    other = buyer(client, admin, "other")
    cid = create_campaign(client, admin)["id"]
    publish(client, admin, cid)
    url = f"{ROOT}/{cid}/claim"
    body = {"idempotency_key": "retry-after-pause"}
    first = client.post(url, headers=owner, json=body)
    assert first.is_success
    assert client.post(f"{ADMIN}/{cid}/status", headers=admin, json={"status": "paused"}).is_success
    again = client.post(url, headers=owner, json=body)
    assert again.status_code == 200
    assert again.json()["data"] == first.json()["data"]
    assert client.post(url, headers=other, json=body).status_code == 409
    assert (
        client.post(url, headers=owner, json={"idempotency_key": "new-after-pause"}).status_code
        == 409
    )
    with client.app.state.session_factory() as db:
        assert db.query(MarketingClaim).count() == 1
        assert db.query(MarketingEvent).filter_by(kind="participate").count() == 1


@pytest.mark.parametrize("mode", ["manual", "sandbox"])
def test_order_retry_binds_discount(client, mode):
    admin = headers(client)
    owner = buyer(client, admin)
    coupon = discount_coupon(client, admin, owner, "retry_discount")
    url, model = (MANUAL, CommerceManualOrder) if mode == "manual" else (ORDERS, CommerceOrder)
    assert client.put(MODE, headers=admin, json={"payment_mode": mode}).is_success
    full = order("full")
    discounted = dict(order("discounted"), coupon_code=coupon)
    assert client.post(url, headers=owner, json=full).json()["data"]["amount_cents"] == 1900
    changed = client.post(url, headers=owner, json=dict(full, coupon_code=coupon))
    assert changed.status_code == 409
    assert coupon_status(client, owner, coupon)["status"] == "active"
    row = client.post(url, headers=owner, json=discounted).json()["data"]
    assert row["amount_cents"] == 1520
    same = dict(discounted, coupon_code=f" {coupon.lower()} ")
    assert client.post(url, headers=owner, json=same).json()["data"]["order_no"] == row["order_no"]
    for code in ("", "another-code"):
        assert (
            client.post(url, headers=owner, json=dict(discounted, coupon_code=code)).status_code
            == 409
        )
    assert coupon_status(client, owner, coupon)["locked_ref"] == row["order_no"]
    with client.app.state.session_factory() as db:
        assert db.query(model).count() == 2
