"""帮助中心：分类、文章、发布、检索、阅读量与反馈。"""

from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member


def h(token):
    return {"Authorization": "Bearer " + token}


def admin_headers(client):
    return h(login(client, "admin@test.com", "Admin2028")["access_token"])


def member(client, ah, email):
    created = synthetic_member(
        client,
        {"email": email, "nickname": "帮助中心用户", "password": "Friend2028"},
    )
    assert created.status_code == 200, created.text
    return h(login(client, email, "Friend2028")["access_token"])


def seed(client, ah):
    category = client.post(
        "/api/v1/admin/help/categories",
        headers=ah,
        json={"name": "会员与支付", "slug": "billing", "description": "购买与退款"},
    )
    assert category.status_code == 200, category.text
    article = client.post(
        "/api/v1/admin/help/articles",
        headers=ah,
        json={
            "category_id": category.json()["data"]["id"],
            "title": "人工订单怎么付款",
            "slug": "manual-order-payment",
            "summary": "联系管理员并上传付款凭证",
            "content": "先在会员页创建人工订单，再联系管理员获取收款方式。",
            "tags": ["付款", "人工订单"],
            "featured": True,
        },
    )
    assert article.status_code == 200, article.text
    return category.json()["data"], article.json()["data"]


def test_help_article_publish_search_view_and_feedback(client):
    ah = admin_headers(client)
    _category, article = seed(client, ah)
    uh = member(client, ah, "help-reader@test.com")
    assert client.get("/api/v1/help/articles", headers=uh).json()["data"] == []
    published = client.post(f"/api/v1/admin/help/articles/{article['id']}/publish", headers=ah)
    assert published.status_code == 200, published.text
    assert published.json()["data"]["status"] == "published"

    categories = client.get("/api/v1/help/categories", headers=uh).json()["data"]
    assert categories[0]["article_count"] == 1
    search = client.get("/api/v1/help/articles?q=%E4%BB%98%E6%AC%BE", headers=uh)
    assert search.status_code == 200, search.text
    assert search.json()["data"][0]["slug"] == "manual-order-payment"

    detail = client.get("/api/v1/help/articles/manual-order-payment", headers=uh)
    assert detail.status_code == 200, detail.text
    assert detail.json()["data"]["views"] == 1
    assert detail.json()["data"]["category"]["slug"] == "billing"
    feedback = client.post(
        "/api/v1/help/articles/manual-order-payment/feedback",
        headers=uh,
        json={"helpful": True, "comment": "步骤清楚"},
    )
    assert feedback.status_code == 200, feedback.text
    changed = client.post(
        "/api/v1/help/articles/manual-order-payment/feedback",
        headers=uh,
        json={"helpful": False, "comment": "还是不清楚"},
    )
    assert changed.json()["data"]["helpful"] is False
    assert (
        client.get("/api/v1/help/articles/manual-order-payment", headers=uh).json()["data"][
            "my_feedback"
        ]["comment"]
        == "还是不清楚"
    )
    summary = client.get("/api/v1/admin/help/summary", headers=ah).json()["data"]
    assert summary["articles"] == 1
    assert summary["published"] == 1
    assert summary["views"] >= 1
    assert summary["not_helpful"] == 1


def test_help_category_disable_hides_articles_and_search(client):
    ah = admin_headers(client)
    category, article = seed(client, ah)
    uh = member(client, ah, "help-hidden@test.com")
    client.post(f"/api/v1/admin/help/articles/{article['id']}/publish", headers=ah)
    disabled = client.patch(
        f"/api/v1/admin/help/categories/{category['id']}",
        headers=ah,
        json={"enabled": False},
    )
    assert disabled.status_code == 200, disabled.text
    assert client.get("/api/v1/help/categories", headers=uh).json()["data"] == []
    assert client.get("/api/v1/help/articles?category=billing", headers=uh).json()["data"] == []
    assert client.get("/api/v1/help/articles/manual-order-payment", headers=uh).status_code == 404

    active = client.post("/api/v1/admin/help/categories", headers=ah,
                         json={"name": "示例分类", "slug": "active"}).json()["data"]
    current = client.post("/api/v1/admin/help/articles", headers=ah, json={
        "category_id": active["id"], "title": "付款示例", "slug": "active-guide",
        "content": "仅为合成说明", "featured": True,
    }).json()["data"]
    assert client.post(f"/api/v1/admin/help/articles/{current['id']}/publish", headers=ah).status_code == 200
    for params in ({}, {"q":"付款"}, {"featured":True}, {"category":"active"}):
        rows = client.get("/api/v1/help/articles", headers=uh, params=params)
        assert rows.status_code == 200
        assert [r["slug"] for r in rows.json()["data"]] == ["active-guide"]
    assert client.get("/api/v1/help/articles/active-guide", headers=uh).status_code == 200
    admin_rows = client.get("/api/v1/admin/help/articles", headers=ah).json()["data"]
    assert {r["slug"] for r in admin_rows} == {"active-guide", "manual-order-payment"}


def test_help_admin_unpublished_article_not_visible(client):
    ah = admin_headers(client)
    _category, article = seed(client, ah)
    uh = member(client, ah, "help-draft@test.com")
    admin_list = client.get("/api/v1/admin/help/articles", headers=ah).json()["data"]
    assert admin_list[0]["status"] == "draft"
    assert client.get("/api/v1/help/articles", headers=uh).json()["data"] == []
    assert client.get(f"/api/v1/admin/help/articles/{article['id']}", headers=ah).json()["data"][
        "content"
    ]
    unpublish = client.post(f"/api/v1/admin/help/articles/{article['id']}/unpublish", headers=ah)
    assert unpublish.status_code == 200


def test_help_duplicate_slugs_return_409(client):
    ah = admin_headers(client)
    category, _ = seed(client, ah)
    duplicate_category = client.post(
        "/api/v1/admin/help/categories",
        headers=ah,
        json={"name": "重复", "slug": "billing"},
    )
    assert duplicate_category.status_code == 409
    duplicate_article = client.post(
        "/api/v1/admin/help/articles",
        headers=ah,
        json={
            "category_id": category["id"],
            "title": "重复文章",
            "slug": "manual-order-payment",
            "content": "正文",
        },
    )
    assert duplicate_article.status_code == 409


def test_help_invalid_slug_and_missing_category(client):
    ah = admin_headers(client)
    bad = client.post(
        "/api/v1/admin/help/categories",
        headers=ah,
        json={"name": "非法", "slug": "Bad Slug"},
    )
    assert bad.status_code == 400
    missing = client.post(
        "/api/v1/admin/help/articles",
        headers=ah,
        json={"category_id": 999, "title": "无分类", "slug": "no-category", "content": "正文"},
    )
    assert missing.status_code == 400


def test_admin_draft_queue_is_distinct_from_default_and_published(client):
    ah = admin_headers(client)
    category, first = seed(client, ah)
    url = "/api/v1/admin/help/articles"
    assert client.post(f"{url}/{first['id']}/publish", headers=ah).status_code == 200
    for n in range(2):
        result = client.post(url, headers=ah, json={"category_id": category["id"],
            "title": f"待发布文章{n}", "slug": f"draft-{n}", "content": "本地合成草稿"})
        assert result.status_code == 200, result.text
    drafts = client.get(url, params={"status": "draft"}, headers=ah).json()["data"]
    assert [a["status"] for a in drafts] == ["draft", "draft"]
    assert [a["id"] for a in client.get(url, params={"status": "draft", "offset": 1},
                                       headers=ah).json()["data"]] == [drafts[1]["id"]]
    assert len(client.get(url, headers=ah).json()["data"]) == 3
