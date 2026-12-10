"""实时事件票据：登录要求、短期票据与非法票据拒绝。"""

from app.tests.conftest import login


def h(token):
    return {"Authorization": "Bearer " + token}


def test_event_ticket_requires_login(client):
    assert client.post("/api/v1/events/ticket").status_code == 401
    data = login(client, "admin@test.com", "Admin2028")
    ticket = client.post("/api/v1/events/ticket", headers=h(data["access_token"]))
    assert ticket.status_code == 200, ticket.text
    payload = ticket.json()["data"]
    assert payload["expires_in"] == 30
    assert payload["ticket"].count(".") == 2


def test_invalid_event_ticket_is_rejected(client):
    response = client.get("/api/v1/events/stream", params={"ticket": "not-a-token"})
    assert response.status_code == 401
    assert response.json()["code"] == 40101
