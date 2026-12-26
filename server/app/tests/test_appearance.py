"""网站装修：公开读取、草稿发布、编辑保护与版本回滚。"""

import pytest

from app.modules.operations.routes import appearance as appearance_routes
from app.tests.conftest import login


def h(token):
    return {"Authorization": "Bearer " + token}


def admin_headers(client):
    data = login(client, "admin@test.com", "Admin2028")
    return h(data["access_token"])


def create_theme(client, ah, name, config):
    res = client.post(
        "/api/v1/admin/appearance",
        headers=ah,
        json={"name": name, "config": config},
    )
    assert res.status_code == 200, res.text
    return res.json()["data"]


def test_theme_defaults_and_validation_does_not_persist(client):
    public = client.get("/api/v1/site/appearance")
    assert public.status_code == 200, public.text
    data = public.json()["data"]
    assert data["is_default"] is True and data["version"] == 0
    assert data["config"]["brand_name"] == "Unbound"

    ah = admin_headers(client)
    assert client.get("/api/v1/admin/appearance", headers=ah).json()["data"]["versions"] == []
    invalid = client.post(
        "/api/v1/admin/appearance/preview",
        headers=ah,
        json={"config": {"primary_color": "red"}},
    )
    assert invalid.status_code == 400, invalid.text
    unknown = client.post(
        "/api/v1/admin/appearance/preview",
        headers=ah,
        json={"config": {"raw_html": "<script>alert(1)</script>"}},
    )
    assert unknown.status_code == 400, unknown.text
    external = client.post(
        "/api/v1/admin/appearance/preview",
        headers=ah,
        json={"config": {"hero_cta_path": "https://evil.example"}},
    )
    assert external.status_code == 400, external.text
    assert client.get("/api/v1/admin/appearance", headers=ah).json()["data"]["versions"] == []


def test_publish_changes_public_theme_and_blocks_edit(client):
    ah = admin_headers(client)
    draft = create_theme(
        client,
        ah,
        "夏日蓝",
        {
            "brand_name": "研时蓝",
            "tagline": "把每一天写进成绩单。",
            "hero_title": "今天只做一件事",
            "hero_subtitle": "专注二十五分钟，然后复盘。",
            "primary_color": "#2563EB",
            "accent_color": "#0EA5E9",
            "show_home_hero": True,
        },
    )
    assert draft["status"] == "draft" and draft["version"] == 1
    public = client.get("/api/v1/site/appearance").json()["data"]
    assert public["is_default"] is True
    published = client.post(f"/api/v1/admin/appearance/{draft['id']}/publish", headers=ah)
    assert published.status_code == 200, published.text
    public = client.get("/api/v1/site/appearance").json()["data"]
    assert public["version"] == 1 and public["config"]["brand_name"] == "研时蓝"
    assert public["config"]["primary_color"] == "#2563eb"
    assert public["config"]["show_home_hero"] is True

    edit = client.patch(
        f"/api/v1/admin/appearance/{draft['id']}",
        headers=ah,
        json={"name": "直接改已发布"},
    )
    assert edit.status_code == 409, edit.text
    second = create_theme(client, ah, "夜间草稿", {"brand_name": "研时夜"})
    assert second["status"] == "draft" and second["version"] == 2


def test_theme_rollback_creates_new_published_version(client):
    ah = admin_headers(client)
    first = create_theme(
        client,
        ah,
        "版本一",
        {"brand_name": "研时一", "primary_color": "#4F46E5", "show_home_hero": False},
    )
    patched = client.patch(
        f"/api/v1/admin/appearance/{first['id']}", headers=ah, json={"name": "版本一已修改"}
    )
    assert patched.status_code == 200, patched.text
    assert (
        client.post(f"/api/v1/admin/appearance/{first['id']}/publish", headers=ah).status_code
        == 200
    )
    second = create_theme(
        client,
        ah,
        "版本二",
        {"brand_name": "研时二", "primary_color": "#EA580C", "show_home_hero": True},
    )
    assert (
        client.post(f"/api/v1/admin/appearance/{second['id']}/publish", headers=ah).status_code
        == 200
    )
    assert client.get("/api/v1/site/appearance").json()["data"]["config"]["brand_name"] == "研时二"

    rollback = client.post(f"/api/v1/admin/appearance/{first['id']}/rollback", headers=ah)
    assert rollback.status_code == 200, rollback.text
    new_version = rollback.json()["data"]
    assert new_version["version"] == 3 and new_version["status"] == "published"
    assert new_version["config"]["brand_name"] == "研时一"
    current = client.get("/api/v1/site/appearance").json()["data"]
    assert current["version"] == 3 and current["config"]["brand_name"] == "研时一"
    versions = client.get("/api/v1/admin/appearance", headers=ah).json()["data"]["versions"]
    assert [row["version"] for row in versions] == [3, 2, 1]
    assert [row["status"] for row in versions] == ["published", "archived", "archived"]
    assert sum(1 for row in versions if row["is_current"]) == 1
    actor_id = client.get("/api/v1/auth/me", headers=ah).json()["data"]["id"]
    audits = client.get(
        "/api/v1/admin/audit-logs", headers=ah, params={"action": "admin.appearance."}
    ).json()["data"]
    assert {row["actor_id"] for row in audits} == {actor_id}
    theme_v1 = f"theme_id={first['id']},version=1"
    theme_v2 = f"theme_id={second['id']},version=2"
    theme_v3 = f"theme_id={new_version['id']},version=3,source_id={first['id']}"
    assert [(row["action"], row["detail"]) for row in reversed(audits)] == [
        ("admin.appearance.create", theme_v1),
        ("admin.appearance.update", theme_v1),
        ("admin.appearance.publish", theme_v1),
        ("admin.appearance.create", theme_v2),
        ("admin.appearance.publish", theme_v2),
        ("admin.appearance.rollback", theme_v3),
    ]


def test_theme_publish_rolls_back_if_audit_write_fails(client, monkeypatch):
    ah = admin_headers(client)
    draft = create_theme(client, ah, "草稿", {"brand_name": "未发布"})

    def fail_audit(*args, **kwargs):
        raise RuntimeError("simulated audit failure")

    monkeypatch.setattr(appearance_routes, "audit", fail_audit)
    with pytest.raises(RuntimeError, match="simulated audit failure"):
        client.post(f"/api/v1/admin/appearance/{draft['id']}/publish", headers=ah)

    public = client.get("/api/v1/site/appearance").json()["data"]
    assert public["version"] == 0
    versions = client.get("/api/v1/admin/appearance", headers=ah).json()["data"]["versions"]
    assert [(row["id"], row["status"]) for row in versions] == [(draft["id"], "draft")]


def test_draft_can_be_patched_and_unknown_field_rejected(client):
    ah = admin_headers(client)
    draft = create_theme(client, ah, "草稿", {"brand_name": "草稿站"})
    patched = client.patch(
        f"/api/v1/admin/appearance/{draft['id']}",
        headers=ah,
        json={"name": "改名草稿", "config": {"brand_name": "改名站", "show_home_hero": True}},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["data"]["name"] == "改名草稿"
    assert patched.json()["data"]["config"]["brand_name"] == "改名站"
    bad = client.patch(
        f"/api/v1/admin/appearance/{draft['id']}",
        headers=ah,
        json={"config": {"brand_name": "x", "sql": "DROP TABLE users"}},
    )
    assert bad.status_code == 400, bad.text
    still = client.get("/api/v1/admin/appearance", headers=ah).json()["data"]["versions"][0]
    assert still["config"]["brand_name"] == "改名站"
