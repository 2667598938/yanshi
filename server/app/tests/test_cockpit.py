"""运营驾驶舱：真实待办、收入汇总与近期业务活动。"""

from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member


def h(token):
    return {"Authorization": "Bearer " + token}


def member(client, ah, email):
    created = synthetic_member(
        client,
        {"email": email, "nickname": "驾驶舱用户", "password": "Friend2028"},
    )
    assert created.status_code == 200, created.text
    return h(login(client, email, "Friend2028")["access_token"])


def test_cockpit_empty_baseline(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    data = client.get("/api/v1/admin/cockpit", headers=ah).json()["data"]
    assert data["queues"]["manual"]["awaiting_contact"] == 0
    assert data["queues"]["support"]["open"] == 0
    assert data["queues"]["marketing"]["active_campaigns"] == 0
    assert data["queues"]["help"]["articles"] == 0
    assert data["commerce"]["manual_received_today_cents"] == 0
    assert data["activity"] == []


def test_cockpit_aggregates_real_queues_and_activity(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    uh = member(client, ah, "cockpit-user@test.com")

    order = client.post(
        "/api/v1/commerce/manual-orders",
        headers=uh,
        json={"sku": "vip_monthly", "idempotency_key": "cockpit-001"},
    )
    assert order.status_code == 200, order.text

    ticket = client.post(
        "/api/v1/support/tickets",
        headers=uh,
        json={
            "category": "payment",
            "subject": "驾驶舱客服待办",
            "description": "付款后会员没有到账，请核对订单。",
        },
    )
    assert ticket.status_code == 200, ticket.text

    notice = client.post(
        "/api/v1/admin/notices",
        headers=ah,
        json={"title": "驾驶舱公告草稿", "content": "这是一条待发布公告", "audience": "all"},
    )
    assert notice.status_code == 200, notice.text

    category = client.post(
        "/api/v1/admin/help/categories",
        headers=ah,
        json={"name": "驾驶舱帮助", "slug": "cockpit-help"},
    )
    assert category.status_code == 200, category.text
    article = client.post(
        "/api/v1/admin/help/articles",
        headers=ah,
        json={
            "category_id": category.json()["data"]["id"],
            "title": "驾驶舱帮助草稿",
            "slug": "cockpit-help-draft",
            "content": "待发布正文",
        },
    )
    assert article.status_code == 200, article.text

    data = client.get("/api/v1/admin/cockpit", headers=ah).json()["data"]
    assert data["queues"]["manual"]["awaiting_contact"] == 1
    assert data["queues"]["support"]["open"] == 1
    assert data["queues"]["support"]["unassigned"] == 1
    assert data["queues"]["notices"]["draft"] == 1
    assert data["queues"]["help"]["draft"] == 1
    assert data["queues"]["help"]["articles"] == 1
    kinds = {item["kind"] for item in data["activity"]}
    assert {"manual_order", "support"} <= kinds
    assert all(item["link"] for item in data["activity"])
    assert data["activity"][0]["at"] >= data["activity"][-1]["at"]
