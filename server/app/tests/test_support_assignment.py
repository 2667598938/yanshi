"""客服分配：客服回复自动认领、我的/未分配筛选与解除分配。"""

from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member


def h(token):
    return {"Authorization": "Bearer " + token}


def test_support_assignment_and_filters(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    me = client.get("/api/v1/admin/members", headers=ah).json()["data"]
    admin_row = next(item for item in me if item["email"] == "admin@test.com")
    synthetic_member(
        client,
        {"email": "assign@test.com", "nickname": "分配用户", "password": "Friend2028"},
    )
    mh = h(login(client, "assign@test.com", "Friend2028")["access_token"])
    ticket = client.post(
        "/api/v1/support/tickets",
        headers=mh,
        json={
            "category": "other",
            "subject": "分配与筛选",
            "description": "客服回复后应自动认领，并可按我的/未分配筛选。",
        },
    ).json()["data"]
    no = ticket["ticket_no"]
    assert ticket["assignee_id"] is None

    agents = client.get("/api/v1/admin/support/agents", headers=ah).json()["data"]
    assert any(item["id"] == admin_row["id"] for item in agents)

    unassigned = client.get("/api/v1/admin/support/tickets?assignee=unassigned", headers=ah).json()[
        "data"
    ]
    assert any(item["ticket_no"] == no for item in unassigned)
    mine = client.get("/api/v1/admin/support/tickets?assignee=me", headers=ah).json()["data"]
    assert all(item["ticket_no"] != no for item in mine)
    assert client.get("/api/v1/admin/support/tickets?assignee=bogus", headers=ah).status_code == 400

    replied = client.post(
        f"/api/v1/admin/support/tickets/{no}/messages",
        headers=ah,
        json={"body": "我来处理这张工单。"},
    ).json()["data"]
    assert replied["assignee_id"] == admin_row["id"]
    mine = client.get("/api/v1/admin/support/tickets?assignee=me", headers=ah).json()["data"]
    assert any(item["ticket_no"] == no for item in mine)
    unassigned = client.get("/api/v1/admin/support/tickets?assignee=unassigned", headers=ah).json()[
        "data"
    ]
    assert all(item["ticket_no"] != no for item in unassigned)

    cleared = client.patch(
        f"/api/v1/admin/support/tickets/{no}", headers=ah, json={"assignee_id": 0}
    ).json()["data"]
    assert cleared["assignee_id"] is None
    assert (
        client.patch(
            f"/api/v1/admin/support/tickets/{no}", headers=ah, json={"assignee_id": 99999}
        ).status_code
        == 404
    )
    regular = next(
        item
        for item in client.get("/api/v1/admin/members", headers=ah).json()["data"]
        if item["email"] == "assign@test.com"
    )
    assert (
        client.patch(
            f"/api/v1/admin/support/tickets/{no}",
            headers=ah,
            json={"assignee_id": regular["id"]},
        ).status_code
        == 404
    )
