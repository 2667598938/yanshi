"""客服运营：自动派单、低分升级回访与绩效报表。"""

from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member


def h(token):
    return {"Authorization": "Bearer " + token}


def test_auto_dispatch_low_rating_follow_up_and_report(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    synthetic_member(
        client,
        {"email": "ops@test.com", "nickname": "运营用户", "password": "Friend2028"},
    )
    mh = h(login(client, "ops@test.com", "Friend2028")["access_token"])
    # 开关默认关闭，不改变旧行为；显式开启后按负载派给唯一客服。
    client.app.state.settings.support_auto_dispatch = True
    created = client.post(
        "/api/v1/support/tickets",
        headers=mh,
        json={
            "category": "other",
            "subject": "自动派单",
            "description": "开启开关后应自动找到客服。",
        },
    )
    ticket = created.json()["data"]
    assert ticket["assignee_id"] is not None
    assert ticket["assignment_source"] == "auto"
    no = ticket["ticket_no"]
    client.patch(f"/api/v1/admin/support/tickets/{no}", headers=ah, json={"status": "resolved"})
    low = client.post(
        f"/api/v1/support/tickets/{no}/rating",
        headers=mh,
        json={"rating": 2, "comment": "没有解决"},
    )
    assert low.status_code == 200, low.text
    payload = low.json()["data"]
    assert payload["priority"] == "high"
    assert payload["follow_up_status"] == "pending"
    done = client.post(
        f"/api/v1/admin/support/tickets/{no}/follow-up",
        headers=ah,
        json={"status": "done", "note": "已电话回访"},
    )
    assert done.status_code == 200, done.text
    assert done.json()["data"]["follow_up_status"] == "done"
    report = client.get("/api/v1/admin/support/report?days=30", headers=ah)
    assert report.status_code == 200, report.text
    rows = report.json()["data"]["agents"]
    assert any(row["low_ratings"] == 1 for row in rows)
    assert any(row["assigned"] >= 1 for row in rows)
