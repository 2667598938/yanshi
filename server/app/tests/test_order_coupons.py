"""折扣券结算：锁定、抵扣、取消释放、履约核销。"""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.models import (
    CommerceLedger,
    CommerceManualLedger,
    CommerceManualOrder,
    CommerceOrder,
    CommercePayment,
    MarketingCampaign,
    MarketingClaim,
    MarketingCoupon,
    MarketingEvent,
)
from app.services.coupon import INVALID_DISCOUNT_MESSAGE, INVALID_DISCOUNT_REASON, discount_terms
from app.tests.conftest import login
from app.tests.test_marketing import create_campaign, publish
from app.tests.test_operations import manual_action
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
        json=manual_action(again, note="已核对到账"),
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


def billing_rows(client):
    # Check changes to existing rows as well as accidental inserts.
    with client.app.state.session_factory() as db:
        return {
            model.__tablename__: db.execute(select(model.__table__).order_by(model.id)).all()
            for model in (
                CommerceManualOrder,
                CommerceOrder,
                CommercePayment,
                CommerceManualLedger,
                CommerceLedger,
                MarketingCoupon,
            )
        }


def test_legacy_discount_unavailable_without_changing_lifecycle(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "legacy-discount@test.com")
    uh = h(user["access_token"])
    other = member(client, ah, "other-discount@test.com")
    oh = h(other["access_token"])
    code = discount_coupon(client, ah, uh, "legacy_discount_20")
    with client.app.state.session_factory() as db:
        row = db.scalar(select(MarketingCoupon).where(MarketingCoupon.code == code))
        row.value = {"kind": "discount", "days": 1, "units": 1}
        coupon_id, owner_id = row.id, row.user_id
        db.commit()

    public = coupon_status(client, uh, code)
    assert public["status"] == "unavailable"
    assert public["unavailable_reason"] == INVALID_DISCOUNT_MESSAGE
    assert "user_id" not in public
    admin_rows = client.get("/api/v1/admin/marketing/coupons", headers=ah).json()["data"]
    item = next(row for row in admin_rows if row["code"] == code)
    assert item["user_id"] == owner_id
    assert item["status"] == "unavailable"
    assert client.get("/api/v1/admin/marketing/coupons", headers=uh).status_code == 403

    good = discount_coupon(client, ah, uh, "explicit_discount_20")
    for mode, endpoint in (("manual", "manual-orders"), ("sandbox", "orders")):
        settings = client.put(
            "/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": mode}
        )
        assert settings.status_code == 200
        route = f"/api/v1/commerce/{endpoint}"
        history = client.post(
            route, headers=uh, json={"sku": "vip_monthly", "idempotency_key": f"history-{mode}"}
        ).json()["data"]
        before = billing_rows(client)
        body = {"sku": "vip_monthly", "coupon_code": code}
        key = f"legacy-retry-{mode}"
        for _ in range(2):
            for result in (
                client.post("/api/v1/commerce/quotes", headers=uh, json=body),
                client.post(route, headers=uh, json={**body, "idempotency_key": key}),
                client.post(f"/api/v1/marketing/coupons/{code}/redeem", headers=uh),
            ):
                assert result.status_code == 409, result.text
                assert result.json()["code"] == 40908
                assert result.json()["message"] == INVALID_DISCOUNT_MESSAGE
            assert billing_rows(client) == before
        # A rejected checkout must not consume the retry key or change old orders.
        body["coupon_code"] = good
        assert (
            client.post(f"/api/v1/marketing/coupons/{good}/redeem", headers=uh).json()["code"]
            == 40903
        )
        quote = client.post("/api/v1/commerce/quotes", headers=uh, json=body).json()["data"]
        order = client.post(
            route,
            headers=uh,
            json={**body, "idempotency_key": key, "confirmation": quote["confirmation"]},
        ).json()["data"]
        assert (order["original_amount_cents"], order["discount_cents"], order["amount_cents"]) == (
            1900,
            380,
            1520,
        )
        assert client.post(f"{route}/{order['order_no']}/cancel", headers=uh).is_success
        assert coupon_status(client, uh, good)["status"] == "active"
        old = client.get(f"{route}/{history['order_no']}", headers=uh).json()["data"]
        assert (old["original_amount_cents"], old["discount_cents"], old["amount_cents"]) == (
            1900,
            0,
            1900,
        )
        denied = client.post(
            f"/api/v1/commerce/{endpoint}",
            headers=oh,
            json={"sku": "vip_monthly", "idempotency_key": "legacy-other", "coupon_code": code},
        )
        assert denied.status_code == 404, denied.text

    with client.app.state.session_factory() as db:
        row = db.get(MarketingCoupon, coupon_id)
        assert row.status == "active"
        assert row.locked_ref is None
        assert row.used_at is None
        assert row.value == {"kind": "discount", "days": 1, "units": 1}
    revoked = client.post(f"/api/v1/admin/marketing/coupons/{coupon_id}/revoke", headers=ah)
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["data"]["status"] == "revoked"
    assert coupon_status(client, uh, code)["status"] == "revoked"


LEGACY_TERMS = {"kind": "discount", "days": 1, "units": 1}
VALID_TERMS = {"kind": "discount", "percent_off": 20}


@pytest.fixture
def legacy_campaign(client):
    ah = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    uh = h(member(client, ah, "historical@test.com")["access_token"])
    campaign = create_campaign(
        client,
        ah,
        code="legacy_campaign",
        activity_type="membership_discount",
        reward_type="coupon",
        reward_value=VALID_TERMS,
        per_user_limit=3,
    )
    cid = campaign["id"]
    publish(client, ah, cid)
    with client.app.state.session_factory() as db:
        db.get(MarketingCampaign, cid).reward_value = LEGACY_TERMS
        db.commit()
    return ah, uh, cid


def test_bad_discount_campaign_explains_unavailability_without_exposure(client, legacy_campaign):
    ah, uh, cid = legacy_campaign
    user = client.get(f"/api/v1/marketing/campaigns?campaign_id={cid}", headers=uh).json()["data"][
        0
    ]
    assert not user["eligible"] and user["reason"] == INVALID_DISCOUNT_MESSAGE
    admin = client.get("/api/v1/admin/marketing/campaigns", headers=ah).json()["data"]
    assert next(c for c in admin if c["id"] == cid)["reward_issue"] == INVALID_DISCOUNT_REASON
    with client.app.state.session_factory() as db:
        assert not db.scalar(select(MarketingEvent.id).filter_by(campaign_id=cid))


@pytest.mark.parametrize("automatic", [True, False])
def test_bad_discount_does_not_consume_quota_or_issue_more_coupons(
    client, legacy_campaign, automatic
):
    ah, uh, cid = legacy_campaign
    with client.app.state.session_factory() as db:
        db.get(MarketingCampaign, cid).auto_approve = automatic
        db.commit()
    path = f"/api/v1/marketing/campaigns/{cid}/claim"
    body = {"idempotency_key": "retry-after-repair"}
    for _ in range(2):
        result = client.post(path, headers=uh, json=body)
        assert result.status_code == 409 and result.json()["code"] == 40908
        assert result.json()["message"] == INVALID_DISCOUNT_MESSAGE
    with client.app.state.session_factory() as db:
        for model in (MarketingClaim, MarketingCoupon, MarketingEvent):
            assert (
                db.scalar(select(func.count()).select_from(model).where(model.campaign_id == cid))
                == 0
            )
    repaired = client.patch(
        f"/api/v1/admin/marketing/campaigns/{cid}", headers=ah, json={"reward_value": VALID_TERMS}
    )
    assert repaired.is_success
    retry = client.post(path, headers=uh, json=body)
    assert retry.json()["data"]["status"] == ("granted" if automatic else "pending")
    assert retry.json()["data"]["reward_snapshot"]["value"] == VALID_TERMS


def test_paused_legacy_discount_cannot_resume_without_explicit_terms(client, legacy_campaign):
    ah, _, cid = legacy_campaign
    path = f"/api/v1/admin/marketing/campaigns/{cid}/status"
    paused = client.post(path, headers=ah, json={"status": "paused"}).json()["data"]
    result = client.post(path, headers=ah, json={"status": "published"})
    assert result.status_code == 409 and result.json()["code"] == 40908
    with client.app.state.session_factory() as db:
        row = db.get(MarketingCampaign, cid)
        assert row.status == "paused" and row.version == paused["version"]
        assert row.reward_value == LEGACY_TERMS


def test_pending_review_uses_original_terms_even_if_campaign_was_repaired(client, legacy_campaign):
    ah, uh, cid = legacy_campaign
    with client.app.state.session_factory() as db:
        campaign = db.get(MarketingCampaign, cid)
        campaign.auto_approve = False
        campaign.reward_value = VALID_TERMS
        db.commit()
    path = f"/api/v1/marketing/campaigns/{cid}/claim"
    body = {"idempotency_key": "pending-legacy-review"}
    original = client.post(path, headers=uh, json=body).json()["data"]
    number = original["claim_no"]
    with client.app.state.session_factory() as db:
        claim = db.scalar(select(MarketingClaim).filter_by(claim_no=number))
        claim.reward_snapshot = {**claim.reward_snapshot, "value": LEGACY_TERMS}
        db.commit()
    review = f"/api/v1/admin/marketing/claims/{number}/review"
    blocked = client.post(review, headers=ah, json={"decision": "approve", "note": "发放"})
    assert blocked.status_code == 409 and blocked.json()["code"] == 40908
    pending = client.get("/api/v1/admin/marketing/claims?status=pending", headers=ah).json()["data"]
    item = next(row for row in pending if row["claim_no"] == number)
    assert item["reward_issue"] == INVALID_DISCOUNT_REASON
    assert item["note"] == "" and item["reviewed_at"] is None and item["granted_at"] is None
    replay = client.post(path, headers=uh, json=body).json()["data"]
    assert replay["claim_no"] == number and replay["status"] == "pending"
    assert replay["reward_snapshot"]["value"] == LEGACY_TERMS
    assert client.get("/api/v1/marketing/coupons", headers=uh).json()["data"] == []
    rejected = client.post(review, headers=ah, json={"decision": "reject", "note": "缺少历史比例"})
    assert rejected.json()["data"]["status"] == "rejected"


def test_valid_pending_discount_survives_invalid_campaign_and_replay(client, legacy_campaign):
    ah, uh, cid = legacy_campaign
    sessions = client.app.state.session_factory
    with sessions() as db:
        row = db.get(MarketingCampaign, cid)
        row.auto_approve = False
        row.reward_value = VALID_TERMS
        db.commit()
    path = f"/api/v1/marketing/campaigns/{cid}/claim"
    body = {"idempotency_key": "keep-valid-discount"}
    original = client.post(path, headers=uh, json=body).json()["data"]
    assert original["status"] == "pending"
    with sessions() as db:
        db.get(MarketingCampaign, cid).reward_value = LEGACY_TERMS
        db.commit()
    approved = client.post(
        f"/api/v1/admin/marketing/claims/{original['claim_no']}/review",
        headers=ah,
        json={"decision": "approve"},
    )
    assert approved.is_success
    replay = client.post(path, headers=uh, json=body).json()["data"]
    assert replay["claim_no"] == original["claim_no"]
    assert replay["coupon"]["code"] == approved.json()["data"]["coupon"]["code"]
    assert replay["coupon"]["value"] == VALID_TERMS
    assert replay["coupon"]["status"] == "active"
    assert len(client.get("/api/v1/marketing/coupons", headers=uh).json()["data"]) == 1


def test_invalid_discount_values_are_not_rounded_or_defaulted():
    for value in (
        {},
        {"percent_off": True},
        {"percent_off": 20.5},
        {"percent_off": "bad"},
        {"percent_off": 20, "min_amount_cents": -1},
        {"percent_off": 20, "max_discount_cents": 1.5},
        [],
        None,
    ):
        with pytest.raises((ValueError, TypeError, OverflowError)):
            discount_terms(value)
    assert discount_terms({"percent_off": 20}) == (20, 0, 0)
    assert discount_terms({"percent_off": 20, "min_amount_cents": None}) == (20, 0, 0)
    assert discount_terms({"percent_off": "20", "min_amount_cents": "100"}) == (20, 100, 0)
