"""用户分群：规则校验、动态成员、公告与营销精准触达。"""

from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member


def h(token):
    return {"Authorization": "Bearer " + token}


def member(client, ah, email, nickname="分群用户"):
    created = synthetic_member(
        client,
        {"email": email, "nickname": nickname, "password": "Friend2028"},
    )
    assert created.status_code == 200, created.text
    return login(client, email, "Friend2028")


def setup(client, ah):
    a = member(client, ah, "segment-a@test.com", "分群甲")
    b = member(client, ah, "segment-b@test.com", "分群乙")
    ticket = client.post(
        "/api/v1/support/tickets",
        headers=h(a["access_token"]),
        json={
            "category": "account",
            "subject": "分群客服用户",
            "description": "只有甲提交过客服工单。",
        },
    )
    assert ticket.status_code == 200, ticket.text
    segment = client.post(
        "/api/v1/admin/segments",
        headers=ah,
        json={
            "code": "support_users",
            "name": "提过客服工单的用户",
            "description": "用于客服回访与补偿活动",
            "rules": {"has_support": True},
        },
    )
    assert segment.status_code == 200, segment.text
    return a, b, segment.json()["data"]


def create_campaign(client, ah, segment_code):
    return client.post(
        "/api/v1/admin/marketing/campaigns",
        headers=ah,
        json={
            "code": "segment_token_gift",
            "activity_type": "token_gift",
            "title": "分群 Token 补偿",
            "audience": "segment",
            "audience_value": [segment_code],
            "total_quota": 10,
            "per_user_limit": 1,
            "budget_cents": 1000,
            "unit_cost_cents": 100,
            "reward_type": "token_units",
            "reward_value": {"units": 100},
            "reward_valid_days": 30,
            "auto_approve": True,
            "placements": ["activity"],
            "config": {"condition": {}},
        },
    )


def test_segment_rules_preview_and_dynamic_members(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    _a, _b, segment = setup(client, ah)
    assert segment["member_count"] == 1
    members = client.get(f"/api/v1/admin/segments/{segment['id']}/members", headers=ah).json()[
        "data"
    ]
    assert members["total"] == 1
    assert members["items"][0]["nickname"] == "分群甲"
    preview = client.post(
        "/api/v1/admin/segments/preview",
        headers=ah,
        json={"rules": {"has_support": True, "vip": "never"}},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["data"]["member_count"] == 1
    empty = client.post(
        "/api/v1/admin/segments",
        headers=ah,
        json={"code": "all_users", "name": "全部用户", "rules": {}},
    )
    assert empty.status_code == 200, empty.text
    assert empty.json()["data"]["member_count"] == 2
    invalid = client.post(
        "/api/v1/admin/segments",
        headers=ah,
        json={"code": "bad_rules", "name": "非法规则", "rules": {"sql": "select 1"}},
    )
    assert invalid.status_code == 400
    invalid_bool = client.post(
        "/api/v1/admin/segments/preview",
        headers=ah,
        json={"rules": {"has_purchase": "yes"}},
    )
    assert invalid_bool.status_code == 400


def test_segment_targets_notice_and_marketing_without_user_ids(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    a, b, segment = setup(client, ah)
    notice = client.post(
        "/api/v1/admin/notices",
        headers=ah,
        json={
            "title": "客服分群专属公告",
            "content": "仅提过工单的用户可见。",
            "audience": "segment",
            "audience_value": ["support_users"],
            "placements": ["home", "message"],
        },
    )
    assert notice.status_code == 200, notice.text
    published = client.post(
        f"/api/v1/admin/notices/{notice.json()['data']['id']}/publish", headers=ah
    )
    assert published.status_code == 200, published.text
    assert published.json()["data"]["notified_users"] == 1

    feed_a = client.get("/api/v1/notices/active", headers=h(a["access_token"])).json()["data"]
    feed_b = client.get("/api/v1/notices/active", headers=h(b["access_token"])).json()["data"]
    assert any(item["title"] == "客服分群专属公告" for item in feed_a)
    assert all(item["title"] != "客服分群专属公告" for item in feed_b)

    campaign = create_campaign(client, ah, segment["code"])
    assert campaign.status_code == 200, campaign.text
    campaign_id = campaign.json()["data"]["id"]
    pub = client.post(
        f"/api/v1/admin/marketing/campaigns/{campaign_id}/status",
        headers=ah,
        json={"status": "published"},
    )
    assert pub.status_code == 200, pub.text
    assert pub.json()["data"]["notified_users"] == 1
    list_a = client.get("/api/v1/marketing/campaigns", headers=h(a["access_token"])).json()["data"]
    list_b = client.get("/api/v1/marketing/campaigns", headers=h(b["access_token"])).json()["data"]
    assert any(item["code"] == "segment_token_gift" for item in list_a)
    assert all(item["code"] != "segment_token_gift" for item in list_b)
    claim_b = client.post(
        f"/api/v1/marketing/campaigns/{campaign_id}/claim",
        headers=h(b["access_token"]),
        json={"idempotency_key": "segment-outsider"},
    )
    assert claim_b.status_code == 403
    claim_a = client.post(
        f"/api/v1/marketing/campaigns/{campaign_id}/claim",
        headers=h(a["access_token"]),
        json={"idempotency_key": "segment-insider"},
    )
    assert claim_a.status_code == 200, claim_a.text


def test_disable_segment_stops_targeting_and_duplicate_code(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    a, _b, segment = setup(client, ah)
    duplicate = client.post(
        "/api/v1/admin/segments",
        headers=ah,
        json={"code": "support_users", "name": "重复", "rules": {}},
    )
    assert duplicate.status_code == 409
    notice = client.post(
        "/api/v1/admin/notices",
        headers=ah,
        json={
            "title": "停用前分群公告",
            "content": "停用分群后，已发送消息仍保留。",
            "audience": "segment",
            "audience_value": ["support_users"],
            "placements": ["home"],
        },
    )
    assert notice.status_code == 200, notice.text
    pub = client.post(f"/api/v1/admin/notices/{notice.json()['data']['id']}/publish", headers=ah)
    assert pub.json()["data"]["notified_users"] == 1
    messages_before = client.get("/api/v1/messages", headers=h(a["access_token"])).json()["data"]
    disabled = client.delete(f"/api/v1/admin/segments/{segment['id']}", headers=ah)
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["data"]["enabled"] is False
    assert (
        client.get(f"/api/v1/admin/segments/{segment['id']}/members", headers=ah).status_code == 404
    )
    preview = client.post(
        "/api/v1/admin/segments/preview", headers=ah, json={"rules": {"has_support": True}}
    )
    assert preview.json()["data"]["member_count"] == 1
    feed = client.get("/api/v1/notices/active", headers=h(a["access_token"])).json()["data"]
    assert all(item["title"] != "停用前分群公告" for item in feed)
    messages_after = client.get("/api/v1/messages", headers=h(a["access_token"])).json()["data"]
    assert any(item["title"] == "停用前分群公告" for item in messages_before)
    assert any(item["title"] == "停用前分群公告" for item in messages_after)
