"""客服满意度：结束前拒绝、一次性评价、重新打开后重置。"""

from app.tests.conftest import login


def h(token):
    return {"Authorization": "Bearer " + token}


def test_ticket_rating_lifecycle_and_cockpit(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    client.post(
        "/api/v1/admin/members",
        headers=ah,
        json={"email": "rating@test.com", "nickname": "评价用户", "password": "Friend2028"},
    )
    mh = h(login(client, "rating@test.com", "Friend2028")["access_token"])
    ticket = client.post(
        "/api/v1/support/tickets",
        headers=mh,
        json={
            "category": "learning",
            "subject": "评价闭环",
            "description": "工单处理完成后提交满意度。",
        },
    ).json()["data"]
    no = ticket["ticket_no"]
    assert (
        client.post(
            f"/api/v1/support/tickets/{no}/rating", headers=mh, json={"rating": 5}
        ).status_code
        == 409
    )

    client.patch(
        f"/api/v1/admin/support/tickets/{no}",
        headers=ah,
        json={"status": "resolved", "priority": "normal"},
    )
    invalid = client.post(f"/api/v1/support/tickets/{no}/rating", headers=mh, json={"rating": 6})
    assert invalid.status_code == 400
    rated = client.post(
        f"/api/v1/support/tickets/{no}/rating",
        headers=mh,
        json={"rating": 5, "comment": "  响应很快  "},
    )
    assert rated.status_code == 200, rated.text
    payload = rated.json()["data"]
    assert payload["rating"] == 5
    assert payload["rating_comment"] == "响应很快"
    assert payload["rated_at"]
    assert (
        client.post(
            f"/api/v1/support/tickets/{no}/rating", headers=mh, json={"rating": 4}
        ).status_code
        == 409
    )

    cockpit = client.get("/api/v1/admin/cockpit", headers=ah).json()["data"]
    assert cockpit["queues"]["support"]["rating_avg"] == 5.0
    assert cockpit["queues"]["support"]["rating_count"] == 1
    assert cockpit["queues"]["support"]["low_ratings"] == 0

    client.post(
        "/api/v1/admin/members",
        headers=ah,
        json={"email": "rating-other@test.com", "nickname": "他人", "password": "Friend2028"},
    )
    oh = h(login(client, "rating-other@test.com", "Friend2028")["access_token"])
    assert (
        client.post(
            f"/api/v1/support/tickets/{no}/rating", headers=oh, json={"rating": 1}
        ).status_code
        == 404
    )

    reopened = client.patch(
        f"/api/v1/admin/support/tickets/{no}", headers=ah, json={"status": "processing"}
    ).json()["data"]
    assert reopened["rating"] is None
    assert reopened["rating_comment"] == ""
    assert reopened["rated_at"] is None

    client.patch(f"/api/v1/admin/support/tickets/{no}", headers=ah, json={"status": "resolved"})
    low = client.post(
        f"/api/v1/support/tickets/{no}/rating",
        headers=mh,
        json={"rating": 2, "comment": "仍需补充说明"},
    )
    assert low.status_code == 200, low.text
    cockpit = client.get("/api/v1/admin/cockpit", headers=ah).json()["data"]
    assert cockpit["queues"]["support"]["rating_avg"] == 2.0
    assert cockpit["queues"]["support"]["rating_count"] == 1
    assert cockpit["queues"]["support"]["low_ratings"] == 1
