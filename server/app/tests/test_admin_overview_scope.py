from datetime import timedelta

from sqlalchemy import select, update

from app.models import Room, RoomMember, RoomPresence, User
from app.tests.conftest import login
from app.tests.test_admin import ADMIN, h, make_member
from app.time import utcnow


def presence(db, room, uid, now, age=0, status="idle"):
    row = db.scalar(
        select(RoomPresence).where(RoomPresence.room_id == room, RoomPresence.user_id == uid)
    )
    if row is None:
        row = RoomPresence(room_id=room, user_id=uid)
        db.add(row)
    row.status = status
    row.last_heartbeat_at = now - timedelta(seconds=age)


def test_overview_aggregates_active_rooms_and_deduplicates_online_accounts(client, monkeypatch):
    ah = h(login(client, **ADMIN)["access_token"])
    a = make_member(client, ah, "overview-a@test.com")["id"]
    b = make_member(client, ah, "overview-b@test.com")["id"]
    from app.tests.conftest import join_friend_room

    for email in ["overview-a@test.com", "overview-b@test.com"]:
        join_friend_room(client, ah, h(login(client, email, "Friend2028")["access_token"]))
    now = utcnow()
    monkeypatch.setattr("app.routers.admin.utcnow", lambda: now)
    with client.app.state.session_factory() as db:
        first = db.scalar(select(Room).order_by(Room.id)).id
        second = Room(code="OVROOM2", name="第二间有效房间", capacity=4)
        dissolved = Room(code="OVROOM3", name="已解散房间", capacity=4, dissolved_at=now)
        db.add_all([second, dissolved])
        db.flush()
        db.add_all(
            [
                RoomMember(room_id=second.id, user_id=a, sharing_confirmed=True),
                RoomMember(room_id=second.id, user_id=b, sharing_confirmed=True),
                RoomMember(room_id=dissolved.id, user_id=1),
            ]
        )
        db.execute(update(RoomPresence).values(status="offline"))
        presence(db, first, 1, now, age=91)
        presence(db, first, a, now, age=60)
        presence(db, second.id, a, now, age=60)
        presence(db, second.id, b, now, age=90)
        presence(db, dissolved.id, 1, now)
        # An old presence row without room membership is not a current occupant.
        presence(db, second.id, 1, now)
        db.commit()
    result = client.get("/api/v1/admin/overview", headers=ah).json()["data"]
    assert result["room_member_count"] == 5  # 3 in first + 2 in second; dissolved excluded.
    # Only the first room is shared with this admin. B's other visit is private.
    assert result["online_count"] == 1
    with client.app.state.session_factory() as db:
        presence(db, second.id, 1, now, status="offline")
        db.add(RoomMember(room_id=second.id, user_id=1, sharing_confirmed=True))
        db.commit()
    result = client.get("/api/v1/admin/overview", headers=ah).json()["data"]
    assert result["room_member_count"] == 6
    assert result["online_count"] == 2  # Both rooms visible, duplicate A counted once.
    assert "room_capacity" not in result


def test_overview_online_respects_group_privacy_and_account_status(client):
    ah = h(login(client, **ADMIN)["access_token"])
    hidden = make_member(client, ah, "overview-hidden@test.com")["id"]
    visible = make_member(client, ah, "overview-visible@test.com")["id"]
    from app.tests.conftest import join_friend_room

    for email in ["overview-hidden@test.com", "overview-visible@test.com"]:
        join_friend_room(client, ah, h(login(client, email, "Friend2028")["access_token"]))
    now = utcnow()
    with client.app.state.session_factory() as db:
        room = db.scalar(select(Room).order_by(Room.id))
        outsider = User(
            email="overview-outsider@test.com",
            nickname="未受邀账号",
            password_hash="unused-fixture",
        )
        db.add(outsider)
        db.flush()
        db.add(RoomMember(room_id=room.id, user_id=outsider.id))
        db.get(User, hidden).is_private_mode = True
        db.execute(update(RoomPresence).values(status="offline"))
        for uid in [hidden, visible, outsider.id]:
            presence(db, room.id, uid, now)
        db.commit()
    result = client.get("/api/v1/admin/overview", headers=ah).json()["data"]
    assert result["online_count"] == 1
    with client.app.state.session_factory() as db:
        db.get(User, visible).status = "banned"
        db.commit()
    assert client.get("/api/v1/admin/overview", headers=ah).json()["data"]["online_count"] == 0


def test_overview_dissolved_rooms_keep_memberships_but_not_occupancy(client):
    ah = h(login(client, **ADMIN)["access_token"])
    with client.app.state.session_factory() as db:
        room = db.scalar(select(Room).order_by(Room.id))
        presence(db, room.id, 1, utcnow())
        room.dissolved_at = utcnow()
        db.commit()
        assert db.scalar(select(RoomMember.id).limit(1)) is not None
    result = client.get("/api/v1/admin/overview", headers=ah).json()["data"]
    assert result["room_member_count"] == 0 and result["online_count"] == 0


def test_overview_cannot_count_a_peer_in_a_different_unshared_room(client):
    from app.tests.test_room_sharing import account, admin, join, room

    owner = admin(client)
    uid, member = account(client, owner, 1)
    shared = room(client, owner, "共同成员")
    join(client, member, shared)
    other = room(client, member, "仅本人加入")

    def online():
        result = client.get("/api/v1/admin/overview", headers=owner)
        assert result.is_success
        return result.json()["data"]["online_count"]

    assert client.post(
        "/api/v1/group/presence",
        headers=member,
        json={"device_id": "phone", "status": "online", "room_id": other["id"]},
    ).is_success
    assert online() == 0
    join(client, owner, other)
    assert online() == 1
    with client.app.state.session_factory() as db:
        seat = db.scalar(select(RoomMember).filter_by(room_id=other["id"], user_id=uid))
        seat.share_revision = ""
        db.commit()
    assert online() == 0
