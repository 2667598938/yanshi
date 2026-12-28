"""Verify the new roles through the ordinary room-detail response."""

from datetime import timedelta

from app.models import Room, User
from app.modules.rooms.services import room_transfer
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


def test_transfer_routes_confirm_identity_deadline_and_revision(client):
    setup = admin(client)
    source, a = account(client, setup, 51)
    target, b = account(client, setup, 52)
    _, c = account(client, setup, 53)
    group = room(client, a)
    join(client, b, group)
    join(client, c, group)
    base = f"/api/v1/rooms/{group['id']}"

    def propose(actor):
        return client.post(base + "/transfers", headers=actor, json={"recipient_id": target})

    def state(actor):
        return client.get(base, headers=actor).json()["data"]

    def decide(actor, decision, revision=1):
        return client.post(
            f"{base}/transfers/{tid}/{decision}", headers=actor, json={"revision": revision}
        )

    assert propose(c).status_code == 403
    for action in ["cancel", "reject", "accept"]:
        tid = propose(a).json()["data"]["id"]
        assert propose(a).status_code == 409
        assert state(a)["transfer"]["recipient_id"] == target
        assert state(b)["transfer"]["giver_id"] == source
        assert not state(c).get("transfer")
        assert decide(c, "accept").status_code == 403
        assert decide(b, "cancel").status_code == 403
        assert decide(a, "reject").status_code == 403
        assert decide(b, "accept", 2).status_code == 409
        assert decide(a if action == "cancel" else b, action).status_code == 200
        assert decide(b, "accept").status_code == 409
        assert not state(a).get("transfer")
        assert state(a)["room"]["my_role"] == ("member" if action == "accept" else "owner")
    assert state(b)["room"]["my_role"] == "owner"
