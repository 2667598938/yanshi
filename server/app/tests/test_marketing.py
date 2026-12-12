"""营销活动：发布、资格、幂等领取、奖励履约、优惠券与真实统计。"""

from datetime import timedelta

from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member
from app.time import utcnow


def h(token):
    return {"Authorization": "Bearer " + token}


def member(client, admin_headers, email):
    synthetic_member(
        client,
        {"email": email, "nickname": "活动用户", "password": "Friend2028"},
    )
    return login(client, email, "Friend2028")


def create_campaign(client, ah, **overrides):
    body = {
        "code": "token_gift_2026",
        "activity_type": "token_gift",
        "title": "冬日 Token 福利",
        "subtitle": "登录即可领取 100 Token",
        "description": "活动奖励仅用于研时 AI 平台。",
        "audience": "all",
        "total_quota": 10,
        "per_user_limit": 1,
        "budget_cents": 10000,
        "unit_cost_cents": 100,
        "reward_type": "token_units",
        "reward_value": {"units": 100},
        "reward_valid_days": 30,
        "auto_approve": True,
        "placements": ["activity", "home"],
        "config": {"condition": {}},
    }
    body.update(overrides)
    response = client.post("/api/v1/admin/marketing/campaigns", headers=ah, json=body)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def publish(client, ah, campaign_id):
    response = client.post(
        f"/api/v1/admin/marketing/campaigns/{campaign_id}/status",
        headers=ah,
        json={"status": "published"},
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_campaign_claim_grants_token_once_and_enforces_limit(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "campaign-token@test.com")
    uh = h(user["access_token"])
    campaign = create_campaign(client, ah)
    published = publish(client, ah, campaign["id"])
    assert published["status"] == "published"
    assert published["notified_users"] == 1

    listed = client.get("/api/v1/marketing/campaigns", headers=uh)
    assert listed.status_code == 200, listed.text
    assert listed.json()["data"][0]["eligible"] is True
    claim = client.post(
        f"/api/v1/marketing/campaigns/{campaign['id']}/claim",
        headers=uh,
        json={"idempotency_key": "claim-token-001"},
    )
    assert claim.status_code == 200, claim.text
    data = claim.json()["data"]
    assert data["status"] == "granted"
    assert data["reward_snapshot"]["token_units"] == 100
    again = client.post(
        f"/api/v1/marketing/campaigns/{campaign['id']}/claim",
        headers=uh,
        json={"idempotency_key": "claim-token-001"},
    ).json()["data"]
    assert again["claim_no"] == data["claim_no"]
    limited = client.post(
        f"/api/v1/marketing/campaigns/{campaign['id']}/claim",
        headers=uh,
        json={"idempotency_key": "claim-token-002"},
    )
    assert limited.status_code == 409
    assert "次数" in limited.text


def test_targeted_campaign_hidden_from_other_users_and_manual_pending(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    target = member(client, ah, "campaign-target@test.com")
    outsider = member(client, ah, "campaign-outsider@test.com")
    me = client.get("/api/v1/auth/me", headers=h(target["access_token"])).json()["data"]
    target_id = me["id"]
    campaign = create_campaign(
        client,
        ah,
        code="targeted_vip_gift",
        activity_type="targeted",
        reward_type="membership_days",
        reward_value={"days": 7},
        auto_approve=False,
        audience="user",
        audience_value=[target_id],
        unit_cost_cents=0,
    )
    publish(client, ah, campaign["id"])
    outsider_items = client.get(
        "/api/v1/marketing/campaigns", headers=h(outsider["access_token"])
    ).json()["data"]
    assert all(item["id"] != campaign["id"] for item in outsider_items)
    target_claim = client.post(
        f"/api/v1/marketing/campaigns/{campaign['id']}/claim",
        headers=h(target["access_token"]),
        json={"idempotency_key": "target-claim-001"},
    )
    assert target_claim.status_code == 200, target_claim.text
    assert target_claim.json()["data"]["status"] == "pending"
    claim_no = target_claim.json()["data"]["claim_no"]
    approved = client.post(
        f"/api/v1/admin/marketing/claims/{claim_no}/review",
        headers=ah,
        json={"decision": "approve", "note": "审核通过"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["data"]["status"] == "granted"
    me = client.get("/api/v1/auth/me", headers=h(target["access_token"])).json()["data"]
    assert me["vip_until"]


def test_coupon_reward_and_redeem_is_idempotent(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "campaign-coupon@test.com")
    uh = h(user["access_token"])
    campaign = create_campaign(
        client,
        ah,
        code="coupon_vip_3d",
        activity_type="coupon",
        reward_type="coupon",
        reward_value={"kind": "membership_days", "days": 3},
        auto_approve=True,
    )
    publish(client, ah, campaign["id"])
    claim = client.post(
        f"/api/v1/marketing/campaigns/{campaign['id']}/claim",
        headers=uh,
        json={"idempotency_key": "coupon-claim-001"},
    )
    assert claim.status_code == 200, claim.text
    detail = claim.json()["data"]
    code = detail["coupon"]["code"]
    assert detail["coupon"]["status"] == "active"
    other = member(client, ah, "campaign-coupon-other@test.com")
    oth = h(other["access_token"])
    assert client.post(f"/api/v1/marketing/coupons/{code}/redeem", headers=oth).status_code == 404
    redeemed = client.post(f"/api/v1/marketing/coupons/{code}/redeem", headers=uh)
    assert redeemed.status_code == 200, redeemed.text
    assert redeemed.json()["data"]["status"] == "used"
    second = client.post(f"/api/v1/marketing/coupons/{code}/redeem", headers=uh)
    assert second.status_code == 409
    me = client.get("/api/v1/auth/me", headers=uh).json()["data"]
    assert me["vip_until"]


def test_campaign_stats_are_business_events_not_hardcoded(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "campaign-stats@test.com")
    uh = h(user["access_token"])
    campaign = create_campaign(
        client,
        ah,
        code="stats_campaign",
        reward_type="token_units",
        reward_value={"units": 50},
    )
    publish(client, ah, campaign["id"])
    client.get("/api/v1/marketing/campaigns", headers=uh)
    client.post(
        f"/api/v1/marketing/campaigns/{campaign['id']}/event",
        headers=uh,
        json={"kind": "click"},
    )
    claim = client.post(
        f"/api/v1/marketing/campaigns/{campaign['id']}/claim",
        headers=uh,
        json={"idempotency_key": "stats-claim-001"},
    )
    assert claim.status_code == 200, claim.text
    stats = client.get(f"/api/v1/admin/marketing/campaigns/{campaign['id']}/stats", headers=ah)
    assert stats.status_code == 200, stats.text
    data = stats.json()["data"]
    assert data["exposure_users"] == 1
    assert data["click_users"] == 1
    assert data["participants"] == 1
    assert data["granted"] == 1
    assert data["reward_cost_cents"] == 100
    assert data["budget_remaining_cents"] == 9900
    assert data["conversion_rate"] == 100


def test_future_campaign_is_not_active(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "campaign-future@test.com")
    uh = h(user["access_token"])
    campaign = create_campaign(
        client,
        ah,
        code="future_campaign",
        starts_at=(utcnow() + timedelta(days=2)).isoformat() + "Z",
    )
    publish(client, ah, campaign["id"])
    items = client.get("/api/v1/marketing/campaigns", headers=uh).json()["data"]
    assert all(item["id"] != campaign["id"] for item in items)
