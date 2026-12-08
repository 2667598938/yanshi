"""客服工单：用户-客服闭环、内部备注隔离与关闭后禁止回复。"""

from app.tests.conftest import login


def h(token):
    return {"Authorization": "Bearer " + token}


def test_ticket_lifecycle_and_internal_note_isolation(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    client.post(
        "/api/v1/admin/members",
        headers=ah,
        json={"email": "ticket@test.com", "nickname": "工单用户", "password": "Friend2028"},
    )
    mh = h(login(client, "ticket@test.com", "Friend2028")["access_token"])

    created = client.post(
        "/api/v1/support/tickets",
        headers=mh,
        json={
            "category": "learning",
            "subject": "专注记录没有同步",
            "description": "手机和电脑看到的今日专注时长不一致，请帮忙核查。",
        },
    )
    assert created.status_code == 200, created.text
    ticket = created.json()["data"]
    assert ticket["status"] == "open"

    assert client.get("/api/v1/support/tickets", headers=mh).json()["data"]
    assert (
        client.post(
            "/api/v1/support/tickets",
            headers=mh,
            json={
                "category": "other",
                "subject": "附件越权",
                "description": "使用不属于自己的附件应被拒绝。",
                "attachment_ids": [999],
            },
        ).status_code
        == 403
    )

    client.post(
        "/api/v1/admin/members",
        headers=ah,
        json={"email": "ticket-other@test.com", "nickname": "他人", "password": "Friend2028"},
    )
    oh = h(login(client, "ticket-other@test.com", "Friend2028")["access_token"])
    assert (
        client.get(f"/api/v1/support/tickets/{ticket['ticket_no']}", headers=oh).status_code == 404
    )

    admin_list = client.get("/api/v1/admin/support/tickets", headers=ah)
    assert admin_list.status_code == 200
    assert any(x["ticket_no"] == ticket["ticket_no"] for x in admin_list.json()["data"])

    reply = client.post(
        f"/api/v1/admin/support/tickets/{ticket['ticket_no']}/messages",
        headers=ah,
        json={"body": "已收到，我们先核对同步日志。"},
    )
    assert reply.status_code == 200, reply.text
    assert reply.json()["data"]["status"] == "waiting_user"

    note = client.post(
        f"/api/v1/admin/support/tickets/{ticket['ticket_no']}/messages",
        headers=ah,
        json={"body": "内部：检查 sync outbox。", "internal": True},
    )
    assert note.status_code == 200

    user_view = client.get(f"/api/v1/support/tickets/{ticket['ticket_no']}", headers=mh).json()[
        "data"
    ]
    assert all("内部" not in m["body"] for m in user_view["messages"])
    assert any("已收到" in m["body"] for m in user_view["messages"])

    user_reply = client.post(
        f"/api/v1/support/tickets/{ticket['ticket_no']}/messages",
        headers=mh,
        json={"body": "补充：今天上午的记录没有出现。"},
    )
    assert user_reply.status_code == 200
    assert user_reply.json()["data"]["status"] == "processing"

    resolved = client.patch(
        f"/api/v1/admin/support/tickets/{ticket['ticket_no']}",
        headers=ah,
        json={"status": "resolved", "priority": "high"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["data"]["closed_at"]
    blocked = client.post(
        f"/api/v1/support/tickets/{ticket['ticket_no']}/messages",
        headers=mh,
        json={"body": "关闭后不应再允许回复。"},
    )
    assert blocked.status_code == 409
