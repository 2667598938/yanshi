"""客服首次响应和解决时长：内部备注不计入，重开保留首响。"""

from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member


def h(token):
    return {"Authorization": "Bearer " + token}


def test_support_first_response_and_resolution_metrics(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    synthetic_member(
        client,
        {"email": "sla@test.com", "nickname": "时长用户", "password": "Friend2028"},
    )
    mh = h(login(client, "sla@test.com", "Friend2028")["access_token"])
    ticket = client.post(
        "/api/v1/support/tickets",
        headers=mh,
        json={
            "category": "learning",
            "subject": "首次响应统计",
            "description": "用于验证客服首次响应和解决时长。",
        },
    ).json()["data"]
    no = ticket["ticket_no"]
    assert ticket["first_response_at"] is None
    assert ticket["first_response_minutes"] is None
    assert ticket["resolution_minutes"] is None

    note = client.post(
        f"/api/v1/admin/support/tickets/{no}/messages",
        headers=ah,
        json={"body": "内部：先看日志，不回复用户。", "internal": True},
    )
    assert note.status_code == 200
    assert note.json()["data"]["first_response_at"] is None

    reply = client.post(
        f"/api/v1/admin/support/tickets/{no}/messages",
        headers=ah,
        json={"body": "已收到，正在核查。"},
    )
    assert reply.status_code == 200, reply.text
    payload = reply.json()["data"]
    assert payload["first_response_at"]
    assert payload["first_response_minutes"] >= 0
    assert payload["resolution_minutes"] is None

    resolved = client.patch(
        f"/api/v1/admin/support/tickets/{no}",
        headers=ah,
        json={"status": "resolved"},
    ).json()["data"]
    assert resolved["resolution_minutes"] is not None

    cockpit = client.get("/api/v1/admin/cockpit", headers=ah).json()["data"]["queues"]["support"]
    assert cockpit["first_response_avg_minutes"] >= 0
    assert cockpit["resolution_avg_minutes"] >= 0
    assert cockpit["unresponded"] == 0

    reopened = client.patch(
        f"/api/v1/admin/support/tickets/{no}",
        headers=ah,
        json={"status": "processing"},
    ).json()["data"]
    assert reopened["first_response_at"] == payload["first_response_at"]
    assert reopened["resolution_minutes"] is None

    waiting = client.post(
        "/api/v1/support/tickets",
        headers=mh,
        json={
            "category": "other",
            "subject": "尚未响应",
            "description": "新工单还没有客服公开回复。",
        },
    ).json()["data"]
    assert waiting["first_response_at"] is None
    cockpit = client.get("/api/v1/admin/cockpit", headers=ah).json()["data"]["queues"]["support"]
    assert cockpit["unresponded"] == 1
