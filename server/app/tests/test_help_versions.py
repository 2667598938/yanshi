"""帮助中心：Markdown/配图、版本回滚、反馈批量处置与 CSV。"""

from io import BytesIO

from app.infra.services.images import solid_image
from app.tests.conftest import login


def h(token):
    return {"Authorization": "Bearer " + token}


def upload_ops(client, token):
    image = BytesIO()
    image.write(solid_image((40, 40), (30, 100, 60), "JPEG"))
    image.seek(0)
    response = client.post(
        "/api/v1/attachments/image?biz=ops",
        headers=h(token),
        files={"file": ("help.jpg", image, "image/jpeg")},
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]["key"]


def test_help_markdown_revisions_and_feedback_ops(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    cat = client.post(
        "/api/v1/admin/help/categories",
        headers=ah,
        json={"name": "使用指南", "slug": "guide", "description": "测试分类"},
    )
    assert cat.status_code == 200, cat.text
    key = upload_ops(client, admin["access_token"])
    created = client.post(
        "/api/v1/admin/help/articles",
        headers=ah,
        json={
            "category_id": cat.json()["data"]["id"],
            "title": "人工订单怎么付",
            "slug": "manual-order-pay",
            "summary": "支付说明",
            "content": "# 步骤\n\n- 打开订单\n- 上传凭证",
            "content_format": "markdown",
            "image_keys": [key],
            "tags": ["支付"],
        },
    )
    assert created.status_code == 200, created.text
    aid = created.json()["data"]["id"]
    assert created.json()["data"]["version"] == 1
    assert created.json()["data"]["image_keys"] == [key]

    published = client.post(f"/api/v1/admin/help/articles/{aid}/publish", headers=ah)
    assert published.status_code == 200, published.text
    public = client.get("/api/v1/help/articles/manual-order-pay", headers=ah).json()["data"]
    assert public["content_format"] == "markdown"
    assert public["image_keys"] == [key]

    patched = client.patch(
        f"/api/v1/admin/help/articles/{aid}",
        headers=ah,
        json={"content": "## 新步骤\n\n正文已更新"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["data"]["version"] == 2
    revisions = client.get(f"/api/v1/admin/help/articles/{aid}/revisions", headers=ah)
    assert revisions.status_code == 200, revisions.text
    rows = revisions.json()["data"]
    assert len(rows) >= 2
    old = min(rows, key=lambda row: row["version"])
    restored = client.post(
        f"/api/v1/admin/help/articles/{aid}/revisions/{old['id']}/restore", headers=ah
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["data"]["version"] == 3
    assert restored.json()["data"]["content"] == "# 步骤\n\n- 打开订单\n- 上传凭证"

    client.post(
        "/api/v1/admin/members",
        headers=ah,
        json={"email": "help-user@test.com", "nickname": "帮助用户", "password": "Friend2028"},
    )
    mh = h(login(client, "help-user@test.com", "Friend2028")["access_token"])
    client.post(
        "/api/v1/help/articles/manual-order-pay/feedback",
        headers=mh,
        json={"helpful": False, "comment": "还是没看懂"},
    )
    listed = client.get("/api/v1/admin/help/feedback?status=open", headers=ah)
    assert listed.status_code == 200
    row = next(item for item in listed.json()["data"] if item["comment"] == "还是没看懂")
    bulk = client.post(
        "/api/v1/admin/help/feedback/bulk",
        headers=ah,
        json={"ids": [row["id"]], "status": "handled", "note": "已补截图"},
    )
    assert bulk.status_code == 200, bulk.text
    assert bulk.json()["data"]["updated"] == 1
    history = client.get(f"/api/v1/admin/help/feedback/{row['id']}/history", headers=ah)
    assert history.status_code == 200, history.text
    assert history.json()["data"][0]["action"] == "bulk_handle"
    exported = client.get("/api/v1/admin/help/feedback/export?status=handled", headers=ah)
    assert exported.status_code == 200, exported.text
    assert "text/csv" in exported.headers["content-type"]
    assert "还是没看懂" in exported.text
