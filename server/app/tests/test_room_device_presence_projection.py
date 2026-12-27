"""Room presence remains tied to the device that reported its location."""

from datetime import timedelta

from app.modules.rooms.services import presence as presence_service
from app.modules.rooms.services import room as room_service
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


def test_background_device_does_not_displace_foreground_room(client):
    owner = admin(client)
    uid, learner = account(client, owner, 1)
    first = room(client, owner, "前台")
    second = room(client, owner, "后台")
    join(client, learner, first)
    join(client, learner, second)

    def location():
        rows = client.get("/api/v1/group/members", headers=owner).json()["data"]
        row = next(m for m in rows if m["id"] == uid)
        return row["status"], row["roomId"]

    post_presence(client, learner, "desktop", "online", first["id"])
    post_presence(client, learner, "mobile", "away", second["id"])
    assert location() == ("online", first["id"])
    assert_member_state(client, owner, first["id"], uid, "online", 1)
    assert read_room(client, owner, second["id"])["room"]["online_count"] == 0
    post_presence(client, learner, "desktop", "offline")
    assert location() == ("away", second["id"])
    assert_member_state(client, owner, first["id"], uid, "offline", 0)
    post_presence(client, learner, "desktop", "idle", first["id"])
    assert location() == ("idle", first["id"])


def test_membership_end_detaches_old_devices_before_rejoining(client):
    owner = admin(client)
    uid, member = account(client, owner, 1)
    first = room(client, owner, "原房间")
    other = room(client, owner, "另一间")
    join(client, member, first)
    join(client, member, other)
    post_presence(client, member, "mobile", "away", other["id"])
    rid = first["id"]
    path = f"/api/v1/rooms/{rid}"
    for removed in (False, True):
        post_presence(client, member, "tablet", "online", rid)
        post_presence(client, member, "desktop", "focusing", rid)
        assert read_room(client, owner, rid)["room"]["online_count"] == 1
        if removed:
            result = client.delete(f"{path}/members/{uid}", headers=owner)
        else:
            result = client.post(f"{path}/leave", headers=member)
        assert result.status_code == 200, result.text
        assert read_room(client, owner, other["id"])["room"]["online_count"] == 1
        join(client, member, read_room(client, owner, rid)["room"])
        post_presence(client, member, "mobile", "away", other["id"])
        state = client.get("/api/v1/group/members", headers=owner).json()["data"]
        assert next(row for row in state if row["id"] == uid)["roomId"] == other["id"]
        assert read_room(client, owner, rid)["room"]["online_count"] == 0
        post_presence(client, member, "desktop", "online", rid)
        assert_member_state(client, owner, rid, uid, "online", 1)


def test_scoped_members_do_not_project_another_room(client):
    viewer = admin(client)
    uid, member = account(client, viewer, 1)
    first = room(client, viewer, "第一间")
    second = room(client, viewer, "另一间")
    for item in (first, second):
        join(client, member, item)
    post_presence(client, member, "desktop", "focusing", second["id"])

    def state(rid):
        response = client.get(f"/api/v1/group/members?room_id={rid}", headers=viewer)
        return next(row for row in response.json()["data"] if row["id"] == uid)

    hidden = state(first["id"])
    assert hidden["roomId"] is None and hidden["roomName"] is None
    assert hidden["status"] == "offline" and not hidden["isOnline"]
    assert state(second["id"])["roomId"] == second["id"]
