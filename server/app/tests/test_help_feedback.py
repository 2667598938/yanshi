"""帮助文章反馈：后台可见、可处置，用户修改后重新打开。"""

from app.tests.conftest import login


def h(token):
    return {"Authorization": "Bearer " + token}


def test_help_feedback_handling_reopens_on_user_edit(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    client.post(
        "/api/v1/admin/members",
        headers=ah,
        json={"email": "feedback@test.com", "nickname": "反馈用户", "password": "Friend2028"},
    )
    uh = h(login(client, "feedback@test.com", "Friend2028")["access_token"])
    category = client.post(
        "/api/v1/admin/help/categories",
        headers=ah,
        json={"name": "反馈测试", "slug": "feedback-test", "description": "", "sort_order": 0},
    ).json()["data"]
    article = client.post(
        "/api/v1/admin/help/articles",
        headers=ah,
        json={
            "category_id": category["id"],
            "title": "反馈测试文章",
            "slug": "feedback-article",
            "summary": "",
            "content": "这是一篇用于反馈处置测试的文章。",
            "tags": [],
        },
    ).json()["data"]
    client.post(f"/api/v1/admin/help/articles/{article['id']}/publish", headers=ah, json={})

    feedback = client.post(
        "/api/v1/help/articles/feedback-article/feedback",
        headers=uh,
        json={"helpful": False, "comment": "步骤不清楚，希望补充截图。"},
    ).json()["data"]
    assert feedback["helpful"] is False

    rows = client.get("/api/v1/admin/help/feedback?status=open", headers=ah).json()["data"]
    row = next(item for item in rows if item["article_slug"] == "feedback-article")
    assert row["comment"] == "步骤不清楚，希望补充截图。"
    assert row["user_nickname"] == "反馈用户"
    assert row["status"] == "open"
    assert client.get("/api/v1/admin/help/feedback?status=bogus", headers=ah).status_code == 400
    assert client.get("/api/v1/admin/help/feedback", headers=uh).status_code == 403

    negative = client.get(
        "/api/v1/admin/help/feedback?status=open&helpful=false", headers=ah
    ).json()["data"]
    assert any(item["id"] == row["id"] for item in negative)
    summary = client.get("/api/v1/admin/help/summary", headers=ah).json()["data"]
    assert summary["feedback_open"] == 1
    assert summary["feedback_negative_open"] == 1

    handled = client.patch(
        f"/api/v1/admin/help/feedback/{row['id']}",
        headers=ah,
        json={"status": "handled", "note": "已补图并更新文章"},
    ).json()["data"]
    assert handled["status"] == "handled"
    assert handled["admin_note"] == "已补图并更新文章"
    assert handled["handled_at"]
    summary = client.get("/api/v1/admin/help/summary", headers=ah).json()["data"]
    assert summary["feedback_open"] == 0
    assert (
        client.patch(
            f"/api/v1/admin/help/feedback/{row['id']}",
            headers=ah,
            json={"status": "closed", "note": ""},
        ).status_code
        == 400
    )
    assert (
        client.patch(
            "/api/v1/admin/help/feedback/99999",
            headers=ah,
            json={"status": "ignored", "note": ""},
        ).status_code
        == 404
    )

    client.post(
        "/api/v1/help/articles/feedback-article/feedback",
        headers=uh,
        json={"helpful": True, "comment": "已补充，现在清楚了。"},
    )
    reopened = client.get("/api/v1/admin/help/feedback?status=open", headers=ah).json()["data"]
    changed = next(item for item in reopened if item["id"] == row["id"])
    assert changed["helpful"] is True
    assert changed["admin_note"] == ""
    assert changed["handled_at"] is None
    summary = client.get("/api/v1/admin/help/summary", headers=ah).json()["data"]
    assert summary["feedback_open"] == 1
    assert summary["feedback_negative_open"] == 0

    cockpit = client.get("/api/v1/admin/cockpit", headers=ah).json()["data"]
    assert cockpit["queues"]["help"]["feedback_open"] == 1


def test_help_feedback_search_and_paging(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    client.post(
        "/api/v1/admin/members",
        headers=ah,
        json={"email": "feedback-page@test.com", "nickname": "分页读者", "password": "Friend2028"},
    )
    uh = h(login(client, "feedback-page@test.com", "Friend2028")["access_token"])
    category = client.post(
        "/api/v1/admin/help/categories",
        headers=ah,
        json={"name": "反馈分页", "slug": "feedback-page", "description": "", "sort_order": 0},
    ).json()["data"]
    cases = [
        ("分页文章一", "alpha_unique 看不清", False),
        ("分页文章二", "beta_unique 步骤缺失", True),
        ("分页文章三", "gamma_unique 想要示例", False),
    ]
    ids = []
    for index, (title, comment, helpful) in enumerate(cases):
        article = client.post(
            "/api/v1/admin/help/articles",
            headers=ah,
            json={
                "category_id": category["id"],
                "title": title,
                "slug": f"feedback-page-{index}",
                "summary": "",
                "content": "分页测试正文。",
                "tags": [],
            },
        ).json()["data"]
        client.post(f"/api/v1/admin/help/articles/{article['id']}/publish", headers=ah, json={})
        client.post(
            f"/api/v1/help/articles/{article['slug']}/feedback",
            headers=uh,
            json={"helpful": helpful, "comment": comment},
        )
        ids.append(article["id"])

    page = client.get(
        "/api/v1/admin/help/feedback?paged=true&status=open&offset=0&limit=2", headers=ah
    ).json()["data"]
    assert page["total"] == 3
    assert len(page["items"]) == 2
    assert page["has_more"] is True
    last = client.get(
        "/api/v1/admin/help/feedback?paged=true&status=open&offset=2&limit=2", headers=ah
    ).json()["data"]
    assert last["total"] == 3
    assert len(last["items"]) == 1
    assert last["has_more"] is False

    by_comment = client.get(
        "/api/v1/admin/help/feedback?paged=true&q=alpha_unique", headers=ah
    ).json()["data"]
    assert by_comment["total"] == 1
    assert by_comment["items"][0]["comment"].startswith("alpha_unique")
    by_title = client.get(
        "/api/v1/admin/help/feedback?paged=true&q=分页文章二", headers=ah
    ).json()["data"]
    assert by_title["total"] == 1
    assert by_title["items"][0]["article_title"] == "分页文章二"
    by_user = client.get(
        "/api/v1/admin/help/feedback?paged=true&q=分页读者", headers=ah
    ).json()["data"]
    assert by_user["total"] == 3
    filtered = client.get(
        "/api/v1/admin/help/feedback?paged=true&q=分页文章&status=open&helpful=false", headers=ah
    ).json()["data"]
    assert filtered["total"] == 2
    assert all(item["helpful"] is False for item in filtered["items"])
    assert (
        client.get(
            "/api/v1/admin/help/feedback?offset=-1", headers=ah
        ).status_code
        == 400
    )
