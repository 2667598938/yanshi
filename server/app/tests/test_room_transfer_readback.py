"""Internal transfer service → ordinary authenticated room-detail readback; no new route."""

from datetime import timedelta

from app.models import Room, User
from app.services import room_transfer
from app.tests.test_room_sharing import account, admin, join, room
from app.time import utcnow


def test_both_members_read_committed_roles_through_normal_room_detail(client):
    setup = admin(client)
    source, a = account(client, setup, 41)
    target, b = account(client, setup, 42)
    group = room(client, a)
    join(client, b, group)
    rid = group["id"]

    def verify(expected_owner):
        for actor, headers in ((source, a), (target, b)):
            response = client.get(f"/api/v1/rooms/{rid}", headers=headers)
            assert response.status_code == 200
            state = response.json()["data"]
            expected = {i: "owner" if i == expected_owner else "member" for i in (source, target)}
            assert {m["user_id"]: m["role"] for m in state["members"]} == expected
            assert state["room"]["my_role"] == expected[actor]

    with client.app.state.session_factory() as db:
        # Synthetic deadline only. Product has no public transfer route, TTL or notification.
        proposal = room_transfer.propose(
            db,
            db.get(User, source),
            db.get(Room, rid),
            target,
            deadline=utcnow() + timedelta(minutes=1),
        )
    verify(source)
    with client.app.state.session_factory() as db:
        room_transfer.accept(db, db.get(User, target), db.get(Room, rid), proposal, revision=1)
    verify(target)
