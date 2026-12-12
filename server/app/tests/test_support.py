"""客服工单：用户-客服闭环、内部备注隔离与关闭后禁止回复。"""

from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member


def h(token):
    return {"Authorization": "Bearer " + token}


def test_ticket_lifecycle_and_internal_note_isolation(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    synthetic_member(
        client,
        {"email": "ticket@test.com", "nickname": "工单用户", "password": "Friend2028"},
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

    synthetic_member(
        client,
        {"email": "ticket-other@test.com", "nickname": "他人", "password": "Friend2028"},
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


def test_ticket_attachments_use_keys_and_authenticated_view(client):
    from io import BytesIO

    from PIL import Image

    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    synthetic_member(
        client,
        {"email": "ticket-img@test.com", "nickname": "附图用户", "password": "Friend2028"},
    )
    mh = h(login(client, "ticket-img@test.com", "Friend2028")["access_token"])
    image = BytesIO()
    Image.new("RGB", (64, 64), (40, 90, 150)).save(image, "JPEG")
    image.seek(0)
    uploaded = client.post(
        "/api/v1/attachments/image?biz=proof",
        headers=mh,
        files={"file": ("proof.jpg", image, "image/jpeg")},
    )
    assert uploaded.status_code == 200, uploaded.text
    key = uploaded.json()["data"]["key"]
    view = client.get(f"/api/v1/attachments/view?key={key}", headers=mh)
    assert view.status_code == 200

    created = client.post(
        "/api/v1/support/tickets",
        headers=mh,
        json={
            "category": "payment",
            "subject": "付款截图已上传",
            "description": "请核对这张人工付款凭证。",
            "attachment_keys": [key],
        },
    )
    assert created.status_code == 200, created.text
    data = created.json()["data"]
    assert data["attachment_ids"]
    assert len(data["attachments"]) == 1
    assert data["attachments"][0]["key"] == key
    assert data["attachments"][0]["url"].startswith("/api/v1/attachments/view?key=")
    user_reply = client.post(
        f"/api/v1/support/tickets/{data['ticket_no']}/messages",
        headers=mh,
        json={"body": "补充截图。", "attachment_keys": [key]},
    )
    assert user_reply.status_code == 200, user_reply.text
    reply_payload = user_reply.json()["data"]["messages"][-1]
    assert reply_payload["attachments"][0]["key"] == key

    admin_image = BytesIO()
    Image.new("RGB", (48, 48), (180, 120, 20)).save(admin_image, "JPEG")
    admin_image.seek(0)
    admin_key = client.post(
        "/api/v1/attachments/image?biz=proof",
        headers=ah,
        files={"file": ("admin-proof.jpg", admin_image, "image/jpeg")},
    ).json()["data"]["key"]
    admin_view = client.get(
        f"/api/v1/admin/support/tickets/{data['ticket_no']}", headers=ah
    ).json()["data"]
    assert admin_view["attachments"][0]["key"] == key
    assert admin_view["messages"][-1]["attachments"][0]["key"] == key

    from sqlalchemy import select

    from app.models import User
    from app.services.attachments import referenced_keys

    with client.app.state.session_factory() as db:
        uid = db.scalar(select(User.id).where(User.email == "ticket-img@test.com"))
        assert key in referenced_keys(db, uid)

    admin_public = client.post(
        f"/api/v1/admin/support/tickets/{data['ticket_no']}/messages",
        headers=ah,
        json={"body": "后台回图。", "attachment_keys": [admin_key]},
    )
    assert admin_public.status_code == 200, admin_public.text
    user_view = client.get(f"/api/v1/support/tickets/{data['ticket_no']}", headers=mh).json()[
        "data"
    ]
    admin_reply = next(item for item in user_view["messages"] if item["body"] == "后台回图。")
    assert admin_reply["attachments"][0]["key"] == admin_key
    assert client.get(f"/api/v1/attachments/view?key={admin_key}", headers=mh).status_code == 200

    internal = client.post(
        f"/api/v1/admin/support/tickets/{data['ticket_no']}/messages",
        headers=ah,
        json={
            "body": "内部：核对这张后台凭证。",
            "internal": True,
            "attachment_keys": [admin_key],
        },
    )
    assert internal.status_code == 200, internal.text
    admin_internal = internal.json()["data"]["messages"][-1]
    assert admin_internal["internal"] is True
    assert admin_internal["attachments"][0]["key"] == admin_key
    user_view = client.get(f"/api/v1/support/tickets/{data['ticket_no']}", headers=mh).json()[
        "data"
    ]
    assert all(item["body"] != "内部：核对这张后台凭证。" for item in user_view["messages"])

    synthetic_member(
        client,
        {"email": "ticket-img-other@test.com", "nickname": "旁人", "password": "Friend2028"},
    )
    oh = h(login(client, "ticket-img-other@test.com", "Friend2028")["access_token"])
    assert client.get(f"/api/v1/attachments/view?key={key}", headers=oh).status_code == 404
    assert client.get(f"/api/v1/attachments/view?key={admin_key}", headers=oh).status_code == 404
    bad = client.post(
        "/api/v1/support/tickets",
        headers=oh,
        json={
            "category": "payment",
            "subject": "盗用附件",
            "description": "不属于自己的图片应被拒绝。",
            "attachment_keys": [key],
        },
    )
    assert bad.status_code == 403


def test_unfinished_queue_filters_before_limit(client):
    from app.models import SupportTicket, User

    ah = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    with client.app.state.session_factory() as db:
        owner = db.query(User).filter_by(email="admin@test.com").one()
        states = ["open", "processing", "waiting_user"] + ["resolved", "closed"] * 51
        for i, status in enumerate(states):
            db.add(SupportTicket(ticket_no=f"QUEUE{i}", user_id=owner.id, subject=status,
                                 description="合成队列", status=status))
        db.commit()
    url = "/api/v1/admin/support/tickets"
    active = client.get(url, headers=ah, params={"status": "unfinished"})
    assert active.status_code == 200
    assert [row["status"] for row in active.json()["data"]] == ["waiting_user", "processing", "open"]
    assert len(client.get(url, headers=ah).json()["data"]) == 100
    assert client.get(url, headers=ah, params={"status": "unknown"}).status_code == 400
