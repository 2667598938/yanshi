"""Room transfer through authenticated API calls and fresh room-detail reads."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

from sqlalchemy import select

from app.models import Audit, Message, Room
from app.models.room import RoomTransfer
from app.tests.test_room_sharing import account, admin, join, room


def test_transfer_requires_both_parties_and_current_revision(client):
    setup = admin(client)
    source, a = account(client, setup, 41)
    target, b = account(client, setup, 42)
    other, c = account(client, setup, 43)
    group = room(client, a)
    join(client, b, group)
    join(client, c, group)
    rid = group["id"]
    path = f"/api/v1/rooms/{rid}"

    def detail(headers):
        return client.get(path, headers=headers).json()["data"]

    def verify(expected_owner):
        for actor, headers in ((source, a), (target, b), (other, c)):
            state = detail(headers)
            expected = {
                i: "owner" if i == expected_owner else "member" for i in (source, target, other)
            }
            assert {m["user_id"]: m["role"] for m in state["members"]} == expected
            assert state["room"]["my_role"] == state["my_role"] == expected[actor]
            assert bool(state["room"]["code"]) == (expected_owner == actor)
            assert state["room"]["owner"]["id"] == expected_owner

    def offer(actor, revision, to=target):
        return client.post(
            path + "/transfer",
            headers=actor,
            json={"to_account": to, "expected_revision": revision},
        )

    def decide(actor, request_id, action, rev=1):
        return client.post(
            f"/api/v1/room-transfers/{request_id}/{action}",
            headers=actor,
            json={"expected_revision": rev},
        )

    assert offer(a, 0, source).status_code == 409
    assert offer(a, 0, 99999).status_code == 409
    assert offer(b, 0).status_code == 403
    verify(source)
    revision = detail(a)["room"]["transfer_revision"]
    assert revision == 0
    for action in ("decline", "cancel", "accept"):
        proposal = offer(a, revision)
        assert proposal.status_code == 200, proposal.text
        request_id = proposal.json()["data"]["id"]
        assert offer(a, request_id, other).status_code == 409
        assert detail(a)["room"]["transfer"] == detail(b)["room"]["transfer"]
        assert "transfer" not in detail(c)["room"]
        assert "transfer_revision" not in detail(c)["room"]
        assert "transfer" not in client.get("/api/v1/rooms", headers=c).text
        for actor, operation in [(a, "accept"), (a, "decline"), (b, "cancel"), (c, action)]:
            assert decide(actor, request_id, operation).status_code == 403
        assert decide(b, request_id, "accept", 2).status_code == 409
        verify(source)
        response = decide(a if action == "cancel" else b, request_id, action)
        assert response.status_code == 200, response.text
        assert response.json()["data"]["revision"] == 2
        assert decide(b, request_id, "accept").status_code == 409
        assert "transfer" not in detail(a)["room"]
        assert "transfer" not in detail(b)["room"]
        if action != "accept":
            assert offer(a, revision).status_code == 409
            verify(source)
        revision = request_id
    verify(target)
    assert detail(b)["room"]["code"] != group["code"]
    assert client.delete(path, headers=a).status_code == 403
    assert client.delete(path + f"/members/{target}", headers=a).status_code == 403
    with client.app.state.session_factory() as db:
        assert [r.state for r in db.scalars(select(RoomTransfer).order_by(RoomTransfer.id))] == [
            "declined",
            "cancelled",
            "accepted",
        ]
        assert sorted(
            db.scalars(select(Audit.user_id).where(Audit.action == "room.transfer.accept"))
        ) == sorted([source, target])
        notifications = db.scalars(
            select(Message).where(Message.dedupe_key.like("room.transfer.%")).order_by(Message.id)
        ).all()
        assert [m.user_id for m in notifications] == [target, target, target, source]
        assert all(m.link == f"/rooms/{rid}" for m in notifications)


def test_transfer_eligibility_and_concurrent_cancel(client, monkeypatch):
    setup = admin(client)
    source, a = account(client, setup, 44)
    target, b = account(client, setup, 45)
    group = room(client, a)
    join(client, b, group)
    rid = group["id"]
    path = f"/api/v1/rooms/{rid}"
    offer = client.post(
        path + "/transfer", headers=a, json={"to_account": target, "expected_revision": 0}
    ).json()["data"]
    request_id = offer["id"]

    def decide(actor, action):
        return client.post(
            f"/api/v1/room-transfers/{request_id}/{action}",
            headers=actor,
            json={"expected_revision": 1},
        ).status_code

    # Capacity can change between the invitation and its acceptance.
    with client.app.state.session_factory.begin() as db:
        db.get(Room, rid).capacity = 100
    assert decide(b, "accept") == 403
    with client.app.state.session_factory.begin() as db:
        assert db.get(Room, rid).owner_id == source
        db.get(Room, rid).capacity = 50
    # Separate API processes cannot rely on a shared Python lock.
    monkeypatch.setattr("app.services.room.room_write_lock", nullcontext())
    with ThreadPoolExecutor(2) as workers:
        accept = workers.submit(decide, b, "accept")
        cancel = workers.submit(decide, a, "cancel")
        assert sorted([accept.result(), cancel.result()]) == [200, 409]
    with client.app.state.session_factory() as db:
        assert db.get(Room, rid).owner_id == (target if accept.result() == 200 else source)
        assert db.get(RoomTransfer, request_id).state == (
            "accepted" if accept.result() == 200 else "cancelled"
        )


def test_transfer_relogin_rechecks_identity_and_room_code(client):
    from app.tests.conftest import login

    setup = admin(client)
    source, owner = account(client, setup, 61)
    target, recipient = account(client, setup, 62)
    _, bystander = account(client, setup, 63)
    group = room(client, owner)
    join(client, recipient, group)
    join(client, bystander, group)
    path = f"/api/v1/rooms/{group['id']}"
    offer = client.post(
        path + "/transfer",
        headers=owner,
        json={"to_account": target, "expected_revision": 0},
    ).json()["data"]
    accept = f"/api/v1/room-transfers/{offer['id']}/accept"
    body = {"expected_revision": offer["revision"]}

    def relogin(number):
        token = login(client, f"circle-{number}@test.com", "Circle2026!")["access_token"]
        return {"Authorization": "Bearer " + token}

    def read(headers):
        return client.get(path, headers=headers).json()["data"]["room"]

    assert client.post("/api/v1/auth/logout", headers=recipient).is_success
    current = relogin(62)
    assert client.post(accept, headers=recipient, json=body).status_code == 401
    assert client.post(accept, headers=bystander, json=body).status_code == 403
    assert read(current)["transfer"]["id"] == offer["id"]
    assert read(owner)["owner"]["id"] == source
    assert client.post(accept, headers=current, json=body).is_success
    assert client.post(accept, headers=current, json=body).status_code == 409

    for number in (61, 62, 63):
        state = read(relogin(number))
        assert state["owner"]["id"] == target
        assert "transfer" not in state
        if number == 62:
            assert state["my_role"] == "owner"
            assert state["code"] and state["code"] != group["code"]
        else:
            assert state["my_role"] == "member"
            assert not state["code"]
