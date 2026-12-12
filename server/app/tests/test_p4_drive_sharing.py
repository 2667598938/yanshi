"""P4 回归：资料区是外链聚合——只存外部网盘链接字符串，不存文件本体。"""

from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member

ADMIN = {"email": "admin@test.com", "password": "Admin2028"}


def h(token):
    return {"Authorization": "Bearer " + token}


def test_resource_url_is_external_link_only_no_file_storage(client):
    """创建资料只接受 url 字符串；响应里没有任何文件/存储字段。"""
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    member = synthetic_member(
        client,
        {"email": "drive1@test.com", "nickname": "资料甲", "password": "Friend2028"},
    ).json()["data"]
    client.put(
        f"/api/v1/admin/members/{member['id']}",
        headers=ah,
        json={"vip_action": "grant", "vip_days": 30, "note": "测试开通会员"},
    )
    mh = h(login(client, "drive1@test.com", "Friend2028")["access_token"])
    created = client.post(
        "/api/v1/resources",
        headers=mh,
        json={
            "title": "英语真题",
            "url": "https://pan.quark.cn/s/abc123",
            "code": "x7k2",
            "category": "英语",
            "intro": "真题合集",
        },
    )
    assert created.status_code == 200, created.text
    data = created.json()["data"]
    assert data["url"] == "https://pan.quark.cn/s/abc123"
    # 不存在任何文件本体/站内存储字段：外链聚合，不建通用网盘存储
    for key in (
        "file_key",
        "storage_key",
        "file_url",
        "attachment_key",
        "file_path",
        "object_key",
        "upload_key",
    ):
        assert key not in data, key
    # 审核通过后详情同样只回显同一个外链字符串
    rid = data["id"]
    assert (
        client.post(
            f"/api/v1/admin/resources/{rid}/review",
            headers=ah,
            json={"action": "approve", "expected_revision": 1},
        ).status_code
        == 200
    )
    detail = client.get(f"/api/v1/resources/{rid}", headers=mh).json()["data"]
    assert detail["url"] == "https://pan.quark.cn/s/abc123"
