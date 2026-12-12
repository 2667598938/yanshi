"""A creation intent is owner-scoped and optional for legacy clients."""
from uuid import uuid4
from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member


def test_intent_is_owner_and_payload_scoped(client):
    keys = []
    for i in range(2):
        email = f"intent{i}@example.invalid"
        synthetic_member(client, {"email":email, "nickname":f"用户{i}", "password":"Friend2028"})
        keys.append({"Authorization":"Bearer " + login(client,email,"Friend2028")["access_token"]})
    payload = {"client_intent":str(uuid4()), "subject":"学习记录", "description":"两个端点不同步"}
    def send(data, owner=0):
        return client.post("/api/v1/support/tickets",headers=keys[owner],json=data)
    first = send(payload)
    assert first.status_code == 200
    no = first.json()["data"]["ticket_no"]
    assert send(payload).json()["data"]["ticket_no"] == no
    assert send({**payload,"description":"另一个不同问题"}).status_code == 409
    assert send(payload,1).json()["data"]["ticket_no"] != no
    assert send({**payload,"client_intent":str(uuid4())}).json()["data"]["ticket_no"] != no
    legacy = {k:v for k,v in payload.items() if k != "client_intent"}
    assert send(legacy).json()["data"]["ticket_no"] != send(legacy).json()["data"]["ticket_no"]
