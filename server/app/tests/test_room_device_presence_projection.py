"""Room presence remains tied to the device that reported its location."""

from datetime import timedelta

from app.services import presence as presence_service
from app.services import room as room_service
from app.tests.test_room_sharing import account, admin, join, room


def post_presence(client, headers, device_id, status, room_id=None):
    response = client.post(
        "/api/v1/group/presence",
        headers=headers,
        json={"device_id": device_id, "status": status, "room_id": room_id},
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["roomId"] == room_id


def read_room(client, viewer, room_id):
    response = client.get(f"/api/v1/rooms/{room_id}", headers=viewer)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def assert_member_state(client, viewer, room_id, uid, status, online_count):
    state = read_room(client, viewer, room_id)
    member = next(row for row in state["members"] if row["user_id"] == uid)
    assert member["presence"]["status"] == status
    assert member["online"] is (status == "online")
    assert state["room"]["online_count"] == online_count


def test_room_filtered_members_do_not_mix_devices_or_report_other_rooms(client, monkeypatch):
    owner = admin(client)
    uid, friend = account(client, owner, 1)
    first = room(client, owner, "目标房间")
    other = room(client, friend, "不在查询范围的公开房", visibility="public")
    join(client, friend, first)
    now = room_service.utcnow()
    monkeypatch.setattr(presence_service, "utcnow", lambda: now)
    monkeypatch.setattr(room_service, "utcnow", lambda: now)

    def read_friend():
        response = client.get(
            "/api/v1/group/members", headers=owner, params={"room_id": first["id"]}
        )
        assert response.status_code == 200
        rows = response.json()["data"]
        assert other["name"] not in response.text
        return next(row for row in rows if row["id"] == uid)

    post_presence(client, friend, "phone", "focusing", other["id"])
    row = read_friend()
    assert row["status"] == "unknown" and row["isOnline"] is None
    assert row["roomId"] is None and row["roomName"] is None
    post_presence(client, friend, "phone", "focusing")
    post_presence(client, friend, "laptop", "away", first["id"])
    row = read_friend()
    assert row["status"] == "away" and row["roomId"] == first["id"]
    assert row["roomName"] == first["name"] and row["isOnline"] is True
    now += timedelta(seconds=presence_service.WINDOW + 1)
    row = read_friend()
    assert row["status"] == "stale" and row["statusText"] == "待确认"
    assert row["isOnline"] is None and row["roomId"] is None
    post_presence(client, friend, "laptop", "offline")
    row = read_friend()
    assert row["status"] == "offline" and row["isOnline"] is False
    assert (
        client.put("/api/v1/users/me", headers=friend, json={"is_private_mode": True}).status_code
        == 200
    )
    post_presence(client, friend, "laptop", "online", first["id"])
    row = read_friend()
    assert row["status"] == "private" and row["isOnline"] is None
    assert row["roomId"] is None and row["roomName"] is None
    assert client.post(f"/api/v1/rooms/{first['id']}/leave", headers=friend).status_code == 200
    result = client.get("/api/v1/group/members", headers=friend, params={"room_id": first["id"]})
    assert result.status_code == 404


def test_delayed_presence_after_kick_does_not_restore_a_visit(client):
    owner = admin(client)
    uid, friend = account(client, owner, 1)
    target = room(client, owner)
    rid = target["id"]
    join(client, friend, target)
    post_presence(client, friend, "phone", "online", rid)
    assert client.delete(f"/api/v1/rooms/{rid}/members/{uid}", headers=owner).status_code == 200
    response = client.post(
        "/api/v1/group/presence",
        headers=friend,
        json={"device_id": "phone", "status": "focusing", "room_id": rid},
    )
    assert response.status_code == 200 and response.json()["data"]["roomId"] is None
    state = read_room(client, owner, rid)
    assert uid not in {row["user_id"] for row in state["members"]}
    assert state["room"]["online_count"] == 0
    assert client.get(f"/api/v1/rooms/{rid}", headers=friend).status_code == 403


def test_room_device_timeout_survives_other_device_refresh(client, monkeypatch):
    owner = admin(client)
    uid, member = account(client, owner, 1)
    first_room_info = room(client, owner, "第一间")
    first_room = first_room_info["id"]
    second_room = room(client, owner, "第二间")
    join(client, member, first_room_info)
    join(client, member, second_room)

    now = room_service.utcnow()
    monkeypatch.setattr(room_service, "utcnow", lambda: now)
    monkeypatch.setattr(presence_service, "utcnow", lambda: now)

    post_presence(client, member, "device-a", "online", first_room)
    assert_member_state(client, owner, first_room, uid, "online", 1)

    now += timedelta(seconds=presence_service.WINDOW + 1)
    assert_member_state(client, owner, first_room, uid, "stale", 0)
    post_presence(client, member, "device-b", "online")
    assert_member_state(client, owner, first_room, uid, "stale", 0)

    post_presence(client, member, "device-b", "online", second_room["id"])
    assert_member_state(client, owner, first_room, uid, "stale", 0)
    assert_member_state(client, owner, second_room["id"], uid, "online", 1)

    post_presence(client, member, "device-a", "offline")
    assert_member_state(client, owner, first_room, uid, "offline", 0)
    assert_member_state(client, owner, second_room["id"], uid, "online", 1)

    post_presence(client, member, "device-b", "online")
    assert_member_state(client, owner, second_room["id"], uid, "offline", 0)
    post_presence(client, member, "device-a", "online", first_room)
    assert_member_state(client, owner, first_room, uid, "online", 1)


def test_room_presence_keeps_private_view_and_explicit_membership_leave(client):
    owner = admin(client)
    uid, member = account(client, owner, 1)
    _, outsider = account(client, owner, 2)
    private_room = room(client, owner)
    room_id = private_room["id"]
    join(client, member, private_room)

    post_presence(client, member, "device-a", "online", room_id)
    response = client.get(f"/api/v1/rooms/{room_id}", headers=outsider)
    assert response.status_code == 403, response.text
    assert response.json()["data"] is None
    response = client.put("/api/v1/users/me", headers=member, json={"is_private_mode": True})
    assert response.status_code == 200, response.text
    post_presence(client, member, "device-b", "online")
    assert_member_state(client, owner, room_id, uid, "private", 0)
    assert_member_state(client, member, room_id, uid, "online", 1)

    response = client.post(f"/api/v1/rooms/{room_id}/leave", headers=member)
    assert response.status_code == 200, response.text
    post_presence(client, member, "device-b", "online")
    state = read_room(client, owner, room_id)
    assert uid not in {row["user_id"] for row in state["members"]}
    assert state["room"]["online_count"] == 0


def test_older_departure_preserves_newer_expired_device_in_same_room(client, monkeypatch):
    owner = admin(client)
    uid, member = account(client, owner, 1)
    room_info = room(client, owner)
    room_id = room_info["id"]
    join(client, member, room_info)

    now = room_service.utcnow()
    monkeypatch.setattr(room_service, "utcnow", lambda: now)
    monkeypatch.setattr(presence_service, "utcnow", lambda: now)

    post_presence(client, member, "older-device", "online", room_id)
    now += timedelta(seconds=10)
    post_presence(client, member, "newer-device", "online", room_id)
    assert_member_state(client, owner, room_id, uid, "online", 1)

    now += timedelta(seconds=presence_service.WINDOW + 1)
    assert_member_state(client, owner, room_id, uid, "stale", 0)
    post_presence(client, member, "older-device", "offline")
    assert_member_state(client, owner, room_id, uid, "stale", 0)
    post_presence(client, member, "newer-device", "offline")
    assert_member_state(client, owner, room_id, uid, "offline", 0)
