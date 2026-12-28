"""帮助中心：分类、文章、发布、检索、阅读量与反馈。"""

from app.tests.conftest import login


def h(token):
    return {"Authorization": "Bearer " + token}


def admin_headers(client):
    return h(login(client, "admin@test.com", "Admin2028")["access_token"])


def member(client, ah, email):
    created = client.post(
        "/api/v1/admin/members",
        headers=ah,
        json={"email": email, "nickname": "帮助中心用户", "password": "Friend2028"},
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


def test_disabled_category_blocks_all_lists_and_feedback_until_reenabled(client):
    ah = admin_headers(client)
    category, article = seed(client, ah)
    uh = member(client, ah, "visibility@test.com")
    admin = "/api/v1/admin/help"
    url = "/api/v1/help/articles"
    feedback = url + "/" + article["slug"] + "/feedback"
    toggle = f"{admin}/categories/{category['id']}"
    assert client.post(f"{admin}/articles/{article['id']}/publish", headers=ah).status_code == 200
    assert client.patch(toggle, headers=ah, json={"enabled": False}).status_code == 200
    lists = [
        client.get(url + suffix, headers=uh).json()["data"]
        for suffix in ("", "?featured=true", "?q=付款", "?q=人工订单")
    ]
    status = client.post(feedback, headers=uh, json={"helpful": True}).status_code
    assert ([len(items) for items in lists], status) == ([0, 0, 0, 0], 404)
    assert client.get(admin + "/articles", headers=ah).json()["data"][0]["id"] == article["id"]
    assert client.patch(toggle, headers=ah, json={"enabled": True}).status_code == 200
    assert client.get(url + "?featured=true", headers=uh).json()["data"][0]["id"] == article["id"]
    assert client.post(feedback, headers=uh, json={"helpful": True}).status_code == 200


def test_search_filters_before_limiting_and_ranks_matches(client):
    from app.models import HelpArticle, HelpCategory
    from app.modules.support.services import help

    with client.app.state.session_factory() as db:
        cat = HelpCategory(slug="docs", name="帮助")
        db.add(cat)
        db.flush()
        for n in range(303):
            db.add(
                HelpArticle(
                    category_id=cat.id,
                    slug=f"manual-{n}",
                    title="人工订单" if n == 301 else "流程",
                    content="人工订单" if n != 302 else "人工订单" + "说明" * 90,
                    status="draft" if n < 301 else "published",
                )
            )
        db.commit()
        conn = db.connection()
        if conn.dialect.name == "sqlite":
            conn.exec_driver_sql(
                "CREATE VIRTUAL TABLE help_articles_fts USING fts5(article_id UNINDEXED, title, summary, content, tags, tokenize='trigram')"
            )
            conn.exec_driver_sql(
                "INSERT INTO help_articles_fts(rowid,article_id,title,summary,content,tags) SELECT id,id,title,summary,content,tags FROM help_articles"
            )
        assert [r["slug"] for r in help.articles(db, q="人工订单")] == ["manual-301", "manual-302"]
        assert [r["slug"] for r in help.articles(db)] == ["manual-302", "manual-301"]
        cat.enabled = 0
        db.flush()
        assert help.articles(db, q="人工订单") == []
        assert len(help.articles(db, q="人工订单", admin=True)) == 100
