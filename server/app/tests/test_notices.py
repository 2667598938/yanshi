"""定向公告：发布、目标人群、站内送达、已读统计与撤回。"""

from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member


def h(token):
    return {"Authorization": "Bearer " + token}


def member(client, ah, email, nickname="公告用户"):
    created = synthetic_member(
        client,
        {"email": email, "nickname": nickname, "password": "Friend2028"},
    )
    assert created.status_code == 200, created.text
    return login(client, email, "Friend2028")


def create_notice(client, ah, **overrides):
    body = {
        "title": "系统维护通知",
        "content": "今晚 23:00 进行短时维护，请提前保存学习记录。",
        "kind": "maintenance",
        "priority": 5,
        "audience": "all",
        "placements": ["top", "home", "message"],
        "link": "/messages",
    }
    body.update(overrides)
    response = client.post("/api/v1/admin/notices", headers=ah, json=body)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def publish(client, ah, notice_id):
    response = client.post(f"/api/v1/admin/notices/{notice_id}/publish", headers=ah)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_notice_publish_fanout_active_feed_and_read_stats(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "notice-all@test.com")
    uh = h(user["access_token"])
    notice = create_notice(client, ah)
    published = publish(client, ah, notice["id"])
    assert published["status"] == "published"
    assert published["notified_users"] >= 1

    feed = client.get("/api/v1/notices/active?placement=home", headers=uh)
    assert feed.status_code == 200, feed.text
    assert feed.json()["data"][0]["title"] == "系统维护通知"

    messages = client.get("/api/v1/messages", headers=uh).json()["data"]
    row = next(item for item in messages if item["title"] == "系统维护通知")
    assert row["kind"] == "notice"
    client.post(f"/api/v1/messages/{row['id']}/read", headers=uh)
    stats = client.get(f"/api/v1/admin/notices/{notice['id']}/stats", headers=ah)
    assert stats.status_code == 200, stats.text
    data = stats.json()["data"]
    assert data["delivered_users"] >= 1
    assert data["read_users"] >= 1
    assert data["read_rate"] > 0


def test_targeted_user_notice_only_reaches_selected_user(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    target = member(client, ah, "notice-target@test.com")
    outsider = member(client, ah, "notice-outsider@test.com")
    target_id = client.get("/api/v1/auth/me", headers=h(target["access_token"])).json()["data"][
        "id"
    ]
    notice = create_notice(
        client,
        ah,
        title="定向学习福利",
        audience="user",
        audience_value=[target_id],
        placements=["home"],
    )
    publish(client, ah, notice["id"])
    target_feed = client.get("/api/v1/notices/active", headers=h(target["access_token"]))
    assert target_feed.json()["data"][0]["title"] == "定向学习福利"
    assert (
        client.get("/api/v1/notices/active", headers=h(outsider["access_token"])).json()["data"]
        == []
    )
    outsider_messages = client.get("/api/v1/messages", headers=h(outsider["access_token"])).json()[
        "data"
    ]
    assert all(item["title"] != "定向学习福利" for item in outsider_messages)


def test_active_notice_limit_applies_after_placement_and_audience(client):
    ah = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    user = member(client, ah, "notice-placement@test.com")
    uh = h(user["access_token"])
    user_id = user["user"]["id"]
    home = create_notice(client, ah, title="首页公告", placements=["home"], priority=1)
    publish(client, ah, home["id"])
    for index in range(32):
        popup = create_notice(client, ah, title=f"弹窗 {index}", placements=["popup"], priority=99)
        publish(client, ah, popup["id"])
        if index + 1 in (29, 30, 32):
            feed = client.get("/api/v1/notices/active?placement=home", headers=uh)
            assert [row["id"] for row in feed.json()["data"]] == [home["id"]]

    targeted = create_notice(
        client,
        ah,
        title="定向首页公告",
        placements=["home"],
        audience="user",
        audience_value=[user_id],
        priority=0,
    )
    publish(client, ah, targeted["id"])
    other_user = create_notice(
        client,
        ah,
        title="其他用户首页公告",
        placements=["home"],
        audience="user",
        audience_value=[user_id + 1000],
        priority=100,
        pinned=True,
    )
    publish(client, ah, other_user["id"])
    feed = client.get("/api/v1/notices/active?placement=home", headers=uh)
    assert [row["id"] for row in feed.json()["data"]] == [targeted["id"], home["id"]]
    popups = client.get("/api/v1/notices/active?placement=popup", headers=uh).json()["data"]
    assert [row["title"] for row in popups] == [f"弹窗 {index}" for index in range(31, 1, -1)]


def test_published_notice_cannot_be_edited_and_can_be_revoked(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    notice = create_notice(client, ah, title="可撤回公告")
    publish(client, ah, notice["id"])
    edit = client.patch(
        f"/api/v1/admin/notices/{notice['id']}",
        headers=ah,
        json={"title": "试图修改"},
    )
    assert edit.status_code == 409
    revoked = client.post(f"/api/v1/admin/notices/{notice['id']}/revoke", headers=ah)
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["data"]["status"] == "revoked"


def test_notice_time_window_filters_and_expired_publish(client):
    from datetime import timedelta

    from app.time import utcnow

    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "notice-time@test.com")
    uh = h(user["access_token"])
    future = (utcnow() + timedelta(hours=2)).isoformat()
    notice = create_notice(client, ah, title="未来公告", starts_at=future)
    publish(client, ah, notice["id"])
    feed = client.get("/api/v1/notices/active", headers=uh).json()["data"]
    assert all(item["title"] != "未来公告" for item in feed)

    past = (utcnow() - timedelta(hours=1)).isoformat()
    expired = create_notice(client, ah, title="已过期公告", ends_at=past)
    response = client.post(f"/api/v1/admin/notices/{expired['id']}/publish", headers=ah)
    assert response.status_code == 409


def test_popup_notice_exposes_message_id_and_read_state(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "notice-popup@test.com")
    uh = h(user["access_token"])
    notice = create_notice(
        client,
        ah,
        title="弹窗公告",
        placements=["popup"],
        force=True,
    )
    publish(client, ah, notice["id"])
    feed = client.get("/api/v1/notices/active?placement=popup", headers=uh).json()["data"]
    row = next(item for item in feed if item["title"] == "弹窗公告")
    assert row["message_id"]
    assert row["is_read"] is False
    client.post(f"/api/v1/messages/{row['message_id']}/read", headers=uh)
    again = client.get("/api/v1/notices/active?placement=popup", headers=uh).json()["data"]
    row2 = next(item for item in again if item["title"] == "弹窗公告")
    assert row2["is_read"] is True
