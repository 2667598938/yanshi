"""密码内测策略下的历史 AI 管理和自习室闭环。"""

import json
from datetime import datetime, timezone
from app.tests.ai_history_fixtures import historical_key, historical_reply
from app.tests.conftest import login
from app.tests.test_rooms import h, make_member


def actors(client):
    client.app.state.settings.auth_password_only = True
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    row = make_member(client, admin, "beta-owner@test.com", "测试研友")
    owner = h(login(client, "beta-owner@test.com", "Friend2028")["access_token"])
    return admin, owner, row["id"]


def test_private_ai_history_import_and_undo_after_retirement(client):
    admin, owner, uid = actors(client)
    assert (
        client.put(
            f"/api/v1/admin/members/{uid}",
            headers=admin,
            json={"vip_action": "grant", "vip_days": 30, "note": "完整闭环验收"},
        ).status_code
        == 200
    )
    assert (
        client.put("/api/v1/users/me", headers=owner, json={"is_private_mode": True}).status_code
        == 200
    )
    historical_key(client, uid, "synthetic-history-key-1234")
    catalog = client.get("/api/v1/ai/catalog", headers=owner).json()["data"]
    assert catalog["personal_api_enabled"] is False and catalog["chat_available"] is False
    answer = (
        "先完成积分练习。\n```yanshi_tasks\n"
        + json.dumps(
            {
                "tasks": [
                    {"title": "明天复习积分", "estimated_min": 30, "accept_criteria": "完成5题"}
                ]
            },
            ensure_ascii=False,
        )
        + "\n```"
    )
    cid, mid = historical_reply(client, owner, answer)
    response = client.post(
        "/api/v1/ai/chat/stream",
        headers=owner,
        json={
            "conversation_id": cid,
            "scene": "plan",
            "content": "基于我的任务安排明天",
        },
    )
    assert (response.status_code, response.json()["code"]) == (409, 40920)
    assert client.get(f"/api/v1/ai/conversations/{cid}", headers=admin).status_code == 404
    messages = client.get(f"/api/v1/ai/conversations/{cid}", headers=owner).json()["data"][
        "messages"
    ]
    assert len(messages) == 1 and messages[0]["content"] == answer
    assert messages[0]["suggested_tasks"][0]["title"] == "明天复习积分"
    url = f"/api/v1/ai/messages/{mid}"
    assert (
        client.post(url + "/import-tasks", headers=owner, json={"confirmed": False}).status_code
        == 400
    )
    first = client.post(url + "/import-tasks", headers=owner, json={"confirmed": True})
    assert first.status_code == 200, first.text
    assert (
        client.post(url + "/import-tasks", headers=owner, json={"confirmed": True}).json()
        == first.json()
    )
    assert (
        client.post(url + "/undo-tasks", headers=owner, json={"confirmed": True}).json()["data"][
            "undo"
        ]["deleted"]
        == 1
    )
    # 重发原请求只返回已撤销回执，不能创建新任务。
    assert (
        client.post(url + "/import-tasks", headers=owner, json={"confirmed": True}).json()["data"][
            "state"
        ]
        == "undone"
    )
    assert client.delete("/api/v1/ai/key", headers=owner).status_code == 200
    assert client.get(f"/api/v1/ai/conversations/{cid}", headers=owner).status_code == 200


def test_private_room_code_presence_privacy_and_global_timer(client):
    admin, owner, uid = actors(client)
    room = client.post(
        "/api/v1/rooms",
        headers=admin,
        json={
            "accept_sharing": True,
            "name": "完整闭环自习室",
            "visibility": "private",
        },
    ).json()["data"]
    path = f"/api/v1/rooms/{room['id']}"
    assert client.get(path, headers=owner).status_code == 403
    assert (
        client.post(path + "/apply", headers=owner, json={"accept_sharing": True}).status_code
        == 410
    )
    assert (
        client.post(
            path + "/join", headers=owner, json={"accept_sharing": True, "code": room["code"]}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/group/presence",
            headers=owner,
            json={
                "device_id": "desktop",
                "room_id": room["id"],
                "status": "focusing",
                "subject_name": "数学",
            },
        ).status_code
        == 200
    )
    mine = next(
        x for x in client.get(path, headers=admin).json()["data"]["members"] if x["user_id"] == uid
    )
    assert mine["online"] and mine["presence"]["status"] == "focusing"
    assert (
        client.post(path + "/messages", headers=owner, json={"content": "今天完成5题"}).status_code
        == 200
    )
    assert (
        client.get(path, headers=admin).json()["data"]["messages"][-1]["content"] == "今天完成5题"
    )
    assert (
        client.put("/api/v1/users/me", headers=owner, json={"is_private_mode": True}).status_code
        == 200
    )
    hidden = next(
        x for x in client.get(path, headers=admin).json()["data"]["members"] if x["user_id"] == uid
    )
    assert hidden["presence"] == {"status": "private"} and "today_sec" not in hidden
    assert client.get(f"/api/v1/group/members/{uid}/learning", headers=admin).status_code == 404
    session = {
        "session_id": "desktop-round",
        "device_id": "desktop",
        "started_at": int(datetime.now(timezone.utc).timestamp() * 1000),
    }
    assert client.post("/api/v1/timer/start", headers=owner, json=session).status_code == 200
    assert (
        client.post(
            "/api/v1/timer/start",
            headers=owner,
            json={**session, "device_id": "phone", "session_id": "phone-round"},
        ).status_code
        == 409
    )
    assert client.post("/api/v1/timer/release", headers=owner, json=session).status_code == 200
    assert client.post(path + "/leave", headers=owner).status_code == 200
    assert client.get(path, headers=owner).status_code == 403
    assert (
        client.post(path + "/messages", headers=owner, json={"content": "不能写入"}).status_code
        == 403
    )
