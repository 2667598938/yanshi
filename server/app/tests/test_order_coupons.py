"""折扣券结算：锁定、抵扣、取消释放、履约核销。"""

from datetime import timedelta

from sqlalchemy import select

from app.models import MarketingCoupon
from app.tests.conftest import login
from app.time import utcnow


def h(token):
    return {"Authorization": "Bearer " + token}


def member(client, ah, email):
    client.post(
        "/api/v1/admin/members",
        headers=ah,
        json={"email": email, "nickname": "折扣用户", "password": "Friend2028"},
    )
    return login(client, email, "Friend2028")


def discount_coupon(client, ah, uh, code):
    campaign = client.post(
        "/api/v1/admin/marketing/campaigns",
        headers=ah,
        json={
            "code": code,
            "activity_type": "membership_discount",
            "title": "会员折扣券",
            "audience": "all",
            "total_quota": 10,
            "per_user_limit": 1,
            "budget_cents": 10000,
            "unit_cost_cents": 100,
            "reward_type": "coupon",
            "reward_value": {
                "kind": "discount",
                "percent_off": 20,
                "max_discount_cents": 500,
                "min_amount_cents": 100,
            },
            "reward_valid_days": 30,
            "auto_approve": True,
            "placements": ["activity"],
            "config": {"condition": {}},
        },
    )
    assert campaign.status_code == 200, campaign.text
    campaign_id = campaign.json()["data"]["id"]
    published = client.post(
        f"/api/v1/admin/marketing/campaigns/{campaign_id}/status",
        headers=ah,
        json={"status": "published"},
    )
    assert published.status_code == 200, published.text
    claimed = client.post(
        f"/api/v1/marketing/campaigns/{campaign_id}/claim",
        headers=uh,
        json={"idempotency_key": "discount-claim-001"},
    )
    assert claimed.status_code == 200, claimed.text
    data = claimed.json()["data"]
    assert data["status"] == "granted"
    return data["coupon"]["code"]


def coupon_status(client, uh, code):
    items = client.get("/api/v1/marketing/coupons", headers=uh).json()["data"]
    return next(item for item in items if item["code"] == code)


def test_coupon_locks_discounts_and_cancel_releases(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "discount-online@test.com")
    uh = h(user["access_token"])
    code = discount_coupon(client, ah, uh, "discount_online_20")
    client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "sandbox"})

    created = client.post(
        "/api/v1/commerce/orders",
        headers=uh,
        json={"sku": "vip_monthly", "idempotency_key": "discount-order-001", "coupon_code": code},
    )
    assert created.status_code == 200, created.text
    order = created.json()["data"]
    assert order["original_amount_cents"] == 1900
    assert order["discount_cents"] == 380
    assert order["amount_cents"] == 1520
    assert order["coupon_code"] == code
    assert coupon_status(client, uh, code)["status"] == "locked"

    cancelled = client.post(f"/api/v1/commerce/orders/{order['order_no']}/cancel", headers=uh)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["data"]["status"] == "closed"
    assert coupon_status(client, uh, code)["status"] == "active"

    again = client.post(
        "/api/v1/commerce/orders",
        headers=uh,
        json={"sku": "vip_monthly", "idempotency_key": "discount-order-002", "coupon_code": code},
    ).json()["data"]
    assert again["amount_cents"] == 1520
    client.post(
        f"/api/v1/commerce/orders/{again['order_no']}/pay", headers=uh, json={"provider": "sandbox"}
    )
    paid = client.post(f"/api/v1/commerce/orders/{again['order_no']}/sandbox-pay", headers=uh)
    assert paid.status_code == 200, paid.text
    assert paid.json()["data"]["status"] == "fulfilled"
    assert coupon_status(client, uh, code)["status"] == "used"


def test_manual_order_uses_coupon_and_releases_on_cancel(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "discount-manual@test.com")
    uh = h(user["access_token"])
    code = discount_coupon(client, ah, uh, "discount_manual_20")
    client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "manual"})

    created = client.post(
        "/api/v1/commerce/manual-orders",
        headers=uh,
        json={"sku": "vip_monthly", "idempotency_key": "manual-discount-001", "coupon_code": code},
    )
    assert created.status_code == 200, created.text
    order = created.json()["data"]
    assert order["amount_cents"] == 1520
    assert order["discount_cents"] == 380
    assert order["coupon_code"] == code
    assert coupon_status(client, uh, code)["status"] == "locked"

    cancelled = client.post(
        f"/api/v1/commerce/manual-orders/{order['order_no']}/cancel", headers=uh
    )
    assert cancelled.status_code == 200, cancelled.text
    assert coupon_status(client, uh, code)["status"] == "active"

    again = client.post(
        "/api/v1/commerce/manual-orders",
        headers=uh,
        json={"sku": "vip_monthly", "idempotency_key": "manual-discount-002", "coupon_code": code},
    ).json()["data"]
    assert again["amount_cents"] == 1520
    confirmed = client.post(
        f"/api/v1/admin/commerce/manual-orders/{again['order_no']}/transition",
        headers=ah,
        json={"action": "confirm", "note": "已核对到账"},
    )
    assert confirmed.status_code == 200, confirmed.text
    fulfilled = client.post(
        f"/api/v1/admin/commerce/manual-orders/{again['order_no']}/transition",
        headers=ah,
        json={"action": "fulfill", "note": ""},
    )
    assert fulfilled.status_code == 200, fulfilled.text
    assert fulfilled.json()["data"]["status"] == "fulfilled"
    assert coupon_status(client, uh, code)["status"] == "used"


def test_discount_coupon_validation_and_non_discount_coupon(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "discount-invalid@test.com")
    uh = h(user["access_token"])
    client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "sandbox"})

    bad = client.post(
        "/api/v1/admin/marketing/campaigns",
        headers=ah,
        json={
            "code": "bad_discount",
            "activity_type": "membership_discount",
            "title": "非法折扣",
            "audience": "all",
            "reward_type": "coupon",
            "reward_value": {"kind": "discount", "percent_off": 99},
            "auto_approve": True,
            "placements": ["activity"],
            "config": {"condition": {}},
        },
    )
    assert bad.status_code == 400

    rows = client.get("/api/v1/marketing/coupons", headers=uh).json()["data"]
    assert all(item["kind"] != "discount" for item in rows)


def test_expired_coupon_lock_is_released(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "discount-expire@test.com")
    uh = h(user["access_token"])
    code = discount_coupon(client, ah, uh, "discount_expire_20")
    client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "sandbox"})
    created = client.post(
        "/api/v1/commerce/orders",
        headers=uh,
        json={"sku": "vip_monthly", "idempotency_key": "expire-order-001", "coupon_code": code},
    ).json()["data"]
    assert coupon_status(client, uh, code)["status"] == "locked"

    with client.app.state.session_factory() as db:
        row = db.scalar(select(MarketingCoupon).where(MarketingCoupon.code == code))
        row.locked_until = utcnow() - timedelta(minutes=1)
        db.commit()

    assert coupon_status(client, uh, code)["status"] == "active"
    again = client.post(
        "/api/v1/commerce/orders",
        headers=uh,
        json={"sku": "vip_monthly", "idempotency_key": "expire-order-002", "coupon_code": code},
    )
    assert again.status_code == 200, again.text
    assert again.json()["data"]["amount_cents"] == created["amount_cents"]
    assert coupon_status(client, uh, code)["status"] == "locked"


def test_manual_coupon_held_until_fulfill_not_released_by_lock_expiry(client):
    """人工订单无过期：锁到期不得释放券供第二单使用（一券两用）。"""
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "discount-manual-held@test.com")
    uh = h(user["access_token"])
    code = discount_coupon(client, ah, uh, "discount_manual_held")
    client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "manual"})

    created = client.post(
        "/api/v1/commerce/manual-orders",
        headers=uh,
        json={"sku": "vip_monthly", "idempotency_key": "manual-held-001", "coupon_code": code},
    )
    assert created.status_code == 200, created.text
    order = created.json()["data"]
    assert order["amount_cents"] == 1520
    with client.app.state.session_factory() as db:
        row = db.scalar(select(MarketingCoupon).where(MarketingCoupon.code == code))
        # 新人工锁无期限；再模拟存量 7 天锁已到期，仍不得自动释放。
        assert row.locked_until is None
        row.locked_until = utcnow() - timedelta(days=1)
        db.commit()

    assert coupon_status(client, uh, code)["status"] == "locked"
    second = client.post(
        "/api/v1/commerce/manual-orders",
        headers=uh,
        json={"sku": "vip_monthly", "idempotency_key": "manual-held-002", "coupon_code": code},
    )
    assert second.status_code == 409, second.text

    # 第一单仍可按折扣价确认履约，券随之核销。
    confirmed = client.post(
        f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition",
        headers=ah,
        json={"action": "confirm", "note": "已核对到账"},
    )
    assert confirmed.status_code == 200, confirmed.text
    fulfilled = client.post(
        f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition",
        headers=ah,
        json={"action": "fulfill"},
    )
    assert fulfilled.status_code == 200, fulfilled.text
    assert fulfilled.json()["data"]["amount_cents"] == 1520
    assert coupon_status(client, uh, code)["status"] == "used"


def test_manual_fulfill_rejected_when_coupon_no_longer_locked_to_order(client):
    """券已被别处核销时，带券人工单不得再按折扣价履约。"""
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "discount-manual-stolen@test.com")
    uh = h(user["access_token"])
    code = discount_coupon(client, ah, uh, "discount_manual_stolen")
    client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "manual"})
    order = client.post(
        "/api/v1/commerce/manual-orders",
        headers=uh,
        json={"sku": "vip_monthly", "idempotency_key": "manual-stolen-001", "coupon_code": code},
    ).json()["data"]
    confirmed = client.post(
        f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition",
        headers=ah,
        json={"action": "confirm"},
    )
    assert confirmed.status_code == 200, confirmed.text
    with client.app.state.session_factory() as db:
        row = db.scalar(select(MarketingCoupon).where(MarketingCoupon.code == code))
        row.status = "used"
        row.locked_ref = None
        row.locked_until = None
        db.commit()

    fulfilled = client.post(
        f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition",
        headers=ah,
        json={"action": "fulfill"},
    )
    assert fulfilled.status_code == 409, fulfilled.text
    assert client.get("/api/v1/vip/status", headers=uh).json()["data"]["is_vip"] is False
    detail = client.get(
        f"/api/v1/admin/commerce/manual-orders/{order['order_no']}", headers=ah
    ).json()["data"]
    assert detail["status"] == "confirmed"
