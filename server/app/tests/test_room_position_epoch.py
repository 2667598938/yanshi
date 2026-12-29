"""Explicit position changes fence off passive devices, including delayed pagehide."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier

import jwt
import pytest

from app.tests.test_room_device_presence_projection import global_card, post_presence, read_room
from app.tests.test_room_sharing import account, admin, join, room

PATH = "/api/v1/group/presence"


@pytest.fixture
def seats(client):
    owner = admin(client)
    uid, user = account(client, owner, 1)
    a, b = room(client, owner, "第一间"), room(client, owner, "第二间")
    for target in (a, b):
        join(client, user, target)
    return owner, uid, user, *(read_room(client, user, r["id"])["room"] for r in (a, b))


def send(client, user, device, target, epoch, seq, action="heartbeat", status="idle"):
    data = dict(
        device_id=device,
        status=status,
        room_id=target["id"] if target else None,
        position_epoch=epoch,
        position_seq=seq,
        position_action=action,
    )
    if action == "enter":
        data["sharing_revision"] = target["sharing"]["revision"]
    result = client.post(PATH, headers=user, json=data)
    assert result.status_code == 200, result.text
    return result.json()["data"]


def test_explicit_takeover_wins_even_when_old_device_stays_focused(client, seats):
    owner, uid, user, a, b = seats
    post_presence(client, user, "legacy", "focusing", a["id"])
    first = send(client, user, "phone", a, 0, 1, "enter", "focusing")
    assert first["positionEpoch"] == 1
    assert send(client, user, "pc", None, 0, 1)["currentRoom"]["id"] == a["id"]
    second = send(client, user, "pc", b, 1, 2, "enter")
    assert second["positionEpoch"] == 2
    assert second["roomId"] == b["id"]
    for action in ("heartbeat", "enter", "leave"):
        old = send(
            client, user, "phone", None if action == "leave" else a, 1, 3, action, "focusing"
        )
        assert old["roomId"] is None and old["positionEpoch"] == 2
        assert old["currentRoom"] == {"id": b["id"], "name": b["name"]}
    assert send(client, user, "phone", a, 2, 4, status="focusing")["roomId"] is None
    assert send(client, user, "phone", None, 2, 5, "leave")["currentRoom"]["id"] == b["id"]
    post_presence(client, user, "legacy", "focusing", None)
    assert (
        client.post(
            PATH,
            headers=user,
            json={"device_id": "legacy", "status": "focusing", "room_id": a["id"]},
        ).json()["data"]["roomId"]
        is None
    )
    send(client, user, "pc", b, 2, 3, status="away")
    assert global_card(client, owner, uid)["roomId"] == b["id"]
    assert global_card(client, owner, uid)["status"] == "away"
    assert [read_room(client, owner, r["id"])["room"]["online_count"] for r in (a, b)] == [0, 1]


def test_reordered_offline_and_duplicate_heartbeats_do_not_rewind_the_same_device(client, seats):
    owner, uid, user, a, b = seats
    send(client, user, "pc", a, 0, 1, "enter")
    send(client, user, "pc", a, 1, 4, status="focusing")
    for seq in (2, 4):
        send(client, user, "pc", None, 1, seq, status="offline")
        send(client, user, "pc", a, 1, seq, status="away")
    assert global_card(client, owner, uid)["status"] == "focusing"
    send(client, user, "pc", None, 1, 5, status="offline")
    assert read_room(client, owner, a["id"])["room"]["online_count"] == 0
    send(client, user, "pc", a, 1, 6, status="online")
    assert global_card(client, owner, uid)["roomId"] == a["id"]
    send(client, user, "pc", b, 1, 7, "enter")
    send(client, user, "pc", None, 1, 8, status="offline")
    assert global_card(client, owner, uid)["roomId"] == b["id"]
    left = send(client, user, "pc", None, 2, 9, "leave")
    assert left["positionEpoch"] == 3 and left["currentRoom"] is None
    assert send(client, user, "pc", b, 2, 10)["roomId"] is None
    assert send(client, user, "pc", b, 3, 11)["roomId"] is None
    assert global_card(client, owner, uid)["roomId"] is None
    assert len(client.get("/api/v1/rooms", headers=user).json()["data"]) == 2


def test_kick_rejoin_and_dissolve_invalidate_position_and_old_entry_intent(client, seats):
    owner, uid, user, a, b = seats
    rid = a["id"]
    send(client, user, "phone", a, 0, 1, "enter")
    assert client.delete(f"/api/v1/rooms/{rid}/members/{uid}", headers=owner).is_success
    join(client, user, read_room(client, owner, rid)["room"])
    denied = send(client, user, "phone", a, 1, 2)
    assert denied["positionEpoch"] == 2 and denied["currentRoom"] is None
    assert send(client, user, "phone", a, 2, 3, "enter")["roomId"] is None
    fresh = read_room(client, user, rid)["room"]
    assert send(client, user, "phone", fresh, 2, 4, "enter")["roomId"] == rid
    assert client.delete(f"/api/v1/rooms/{rid}", headers=owner).is_success
    ended = send(client, user, "phone", fresh, 3, 5)
    assert ended["currentRoom"] is None and ended["positionEpoch"] == 4
    assert send(client, user, "pc", b, 4, 1, "enter")["roomId"] == b["id"]


def test_only_one_of_two_concurrent_claims_can_advance_the_same_epoch(client, seats):
    owner, uid, user, a, b = seats
    start = Barrier(2)

    def claim(device, target):
        start.wait(timeout=10)
        return send(client, user, device, target, 0, 1, "enter")

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(claim, "phone", a), pool.submit(claim, "pc", b)]
        results = [f.result(timeout=20) for f in futures]
    assert [r["positionEpoch"] for r in results] == [1, 1]
    chosen = [r["roomId"] for r in results if r["roomId"]]
    assert len(chosen) == 1
    assert global_card(client, owner, uid)["roomId"] == chosen[0]
    assert all(r["currentRoom"]["id"] == chosen[0] for r in results)


def test_partial_protocol_cannot_fall_back_to_an_unversioned_claim(client, seats):
    owner, uid, user, a, _ = seats
    base = dict(device_id="pc", status="idle", room_id=a["id"])
    for extra in (
        {"position_seq": 1},
        {"position_epoch": 0},
        {"position_action": "enter"},
        {"position_epoch": 0, "position_seq": 1, "position_action": "enter"},
        {"position_epoch": 0, "position_seq": 0},
    ):
        result = client.post(PATH, headers=user, json={**base, **extra})
        assert result.status_code == 400
    assert global_card(client, owner, uid)["roomId"] is None


def test_only_a_current_page_reload_can_resume_and_late_pagehide_is_ignored(
    client, seats, monkeypatch
):
    from datetime import timedelta

    from app.services import presence

    owner, uid, user, a, b = seats
    now = presence.utcnow()
    monkeypatch.setattr(presence, "utcnow", lambda: now)

    def reload(previous, device, epoch, target):
        r = client.post(
            PATH,
            headers=user,
            json=dict(
                status="idle",
                room_id=target["id"],
                device_id=device,
                previous_device_id=previous,
                position_epoch=epoch,
                position_seq=1,
                position_action="resume",
            ),
        )
        assert r.status_code == 200
        return r.json()["data"]

    send(client, user, "old", a, 0, 1, "enter")
    send(client, user, "old", None, 1, 2, status="offline")
    assert reload("old", "new", 1, b)["roomId"] is None
    assert reload("old", "new", 1, a)["positionEpoch"] == 2
    send(client, user, "old", None, 1, 3, status="offline")
    assert global_card(client, owner, uid)["roomId"] == a["id"]
    assert reload("old", "copy", 2, a)["roomId"] is None
    send(client, user, "pc", b, 2, 1, "enter")
    assert reload("new", "reload", 2, a)["roomId"] is None
    now += timedelta(seconds=presence.WINDOW + 1)
    assert reload("pc", "late", 3, b)["currentRoom"] is None
    assert send(client, user, "phone", None, 3, 10)["currentRoom"] is None


def test_same_room_takeover_does_not_bridge_rank_intervals(client, seats, monkeypatch):
    from datetime import UTC, timedelta

    from app.services import presence
    from app.tests.test_group_v1 import push
    from app.tests.test_room import session_record
    from app.tests.test_room_scopes import beat, grant

    owner, uid, user, a, _ = seats
    rid = a["id"]
    assert grant(client, user, rid, "ranking").is_success
    share = read_room(client, user, rid)["room"]["sharing"]["revision"]
    start = presence.utcnow() - timedelta(minutes=2)
    monkeypatch.setattr(presence, "utcnow", lambda: start + timedelta(seconds=sec))
    for sec, device, epoch, seq, claim in [
        (0, "phone", 0, 1, True),
        (10, "phone", 1, 2, False),
        (20, "pc", 1, 1, True),
        (22, "phone", 1, 3, False),
        (30, "pc", 2, 2, False),
        (35, "phone", 2, 4, True),
        (40, "pc", 2, 3, False),
        (45, "phone", 3, 5, False),
    ]:
        entry = {"position_action": "enter", "sharing_revision": share} if claim else {}
        beat(
            client,
            user,
            rid,
            sec,
            device_id=device,
            position_epoch=epoch,
            position_seq=seq,
            **entry,
        )
    end = (start + timedelta(seconds=45)).replace(tzinfo=UTC)
    push(client, user, [session_record("study", 45, ended_at=end)])
    assert read_room(client, owner, rid)["ranking"]["all"] == [{"user_id": uid, "sec": 30}]


def second_login(client):
    from app.tests.conftest import login

    session = login(client, "circle-1@test.com", "Circle2026!")
    return {"Authorization": "Bearer " + session["access_token"]}


@pytest.mark.parametrize("logout_kind", ["refresh", "bearer", "rotated", "after_pagehide"])
def test_logout_closes_only_the_current_login_and_fences_old_room_recovery(
    client, seats, logout_kind
):
    owner, uid, user, a, _ = seats
    send(client, user, "phone", a, 0, 1, "enter", "focusing")
    assert read_room(client, owner, a["id"])["room"]["online_count"] == 1
    headers = user
    if logout_kind == "bearer":
        client.cookies.clear()
    elif logout_kind == "refresh":
        headers = {}
    elif logout_kind == "rotated":
        refreshed = client.post("/api/v1/auth/refresh")
        assert refreshed.is_success
        headers = {"Authorization": "Bearer " + refreshed.json()["data"]["access_token"]}
    else:
        send(client, user, "phone", None, 1, 2, status="offline")
    assert client.post("/api/v1/auth/logout", headers=headers).is_success
    assert client.get("/api/v1/auth/me", headers=user).status_code == 401
    room = read_room(client, owner, a["id"])
    assert room["room"]["online_count"] == 0
    assert (
        next(p for p in room["members"] if p["user_id"] == uid)["presence"]["status"] == "offline"
    )
    again = second_login(client)
    stale = send(client, again, "phone", a, 1, 7)
    assert stale["positionEpoch"] == 2 and stale["currentRoom"] is None
    assert send(client, again, "phone", a, 2, 8, "enter")["roomId"] == a["id"]


def test_late_logout_with_a_newer_browser_cookie_preserves_new_controller(client, seats):
    owner, uid, user, a, b = seats
    send(client, user, "phone", a, 0, 1, "enter")
    another = second_login(client)
    send(client, another, "desktop", b, 1, 1, "enter")
    # This request started in an older tab. The browser now supplies the newer cookie.
    assert client.post("/api/v1/auth/logout", headers=user).is_success
    assert client.get("/api/v1/auth/me", headers=user).status_code == 401
    assert client.get("/api/v1/auth/me", headers=another).status_code == 200
    assert client.post("/api/v1/auth/refresh").is_success
    assert send(client, another, "desktop", b, 2, 2)["positionAccepted"]
    assert global_card(client, owner, uid)["roomId"] == b["id"]


@pytest.mark.parametrize("new_login", [False, True])
def test_expired_access_can_only_log_out_with_its_own_refresh_cookie(
    client, seats, monkeypatch, new_login
):
    owner, _uid, user, first, _ = seats
    active = second_login(client) if new_login else user
    send(client, active, "pc", first, 0, 1, "enter")

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(
                seconds=client.app.state.settings.access_seconds + 5
            )

    with monkeypatch.context() as context:
        context.setattr(jwt.api_jwt, "datetime", Later)
        assert client.get("/api/v1/auth/me", headers=user).json()["code"] == 40102
        assert client.post("/api/v1/auth/logout", headers=user).is_success
    assert read_room(client, owner, first["id"])["room"]["online_count"] == int(new_login)
    assert client.post("/api/v1/auth/refresh").status_code == (200 if new_login else 401)


def test_relogin_cannot_resume_a_different_login_even_with_the_same_document_id(client, seats):
    owner, uid, user, a, b = seats
    send(client, user, "phone", a, 0, 1, "enter")
    another = second_login(client)
    assert not send(client, another, "phone", a, 1, 2, status="focusing")["positionAccepted"]
    resume = client.post(
        PATH,
        headers=another,
        json=dict(
            device_id="fresh",
            previous_device_id="phone",
            position_epoch=1,
            position_seq=1,
            room_id=a["id"],
            status="idle",
            position_action="resume",
        ),
    )
    assert not resume.json()["data"]["positionAccepted"]
    assert global_card(client, owner, uid)["status"] == "idle"
    assert send(client, another, "phone", b, 1, 3, "enter")["positionAccepted"]


def test_authenticated_heartbeat_delayed_until_after_logout_cannot_open_a_visit(
    client, seats, monkeypatch
):
    from threading import Event

    from app.services import presence

    owner, _, user, a, _ = seats
    ready, resume = Event(), Event()
    original = presence.lock_presence

    def wait_for_logout(db, actor):
        ready.set()
        assert resume.wait(timeout=10)
        original(db, actor)

    monkeypatch.setattr(presence, "lock_presence", wait_for_logout)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(
            client.post,
            PATH,
            headers=user,
            json=dict(
                device_id="late",
                room_id=a["id"],
                status="focusing",
                position_epoch=0,
                position_seq=1,
                position_action="enter",
                sharing_revision=a["sharing"]["revision"],
            ),
        )
        try:
            assert ready.wait(timeout=10)
            assert client.post("/api/v1/auth/logout", headers=user).is_success
        finally:
            resume.set()
        assert future.result(timeout=10).status_code == 401
    assert read_room(client, owner, a["id"])["room"]["online_count"] == 0


def test_logout_does_not_clear_another_accounts_cookie_or_their_live_seat(client, seats):
    owner, uid, user, first, _ = seats
    send(client, user, "phone", first, 0, 1, "enter")
    # The same browser signed in elsewhere after the owner opened this tab.
    assert client.post("/api/v1/auth/logout", headers=owner).is_success
    assert client.get("/api/v1/auth/me", headers=owner).status_code == 401
    assert client.get("/api/v1/auth/me", headers=user).status_code == 200
    assert client.post("/api/v1/auth/refresh").json()["data"]["user"]["id"] == uid
    assert read_room(client, user, first["id"])["room"]["online_count"] == 1


def test_legacy_device_logout_after_refresh_keeps_independent_login_online(client, seats):
    owner, uid, user, first, other = seats
    post_presence(client, user, "phone", "idle", first["id"])
    refreshed = client.post("/api/v1/auth/refresh").json()["data"]
    other_login = second_login(client)
    post_presence(client, other_login, "desktop", "focusing", other["id"])
    assert client.post(
        "/api/v1/auth/logout", headers={"Authorization": "Bearer " + refreshed["access_token"]}
    ).is_success
    assert global_card(client, owner, uid)["roomId"] == other["id"]
    assert client.post("/api/v1/auth/logout", headers=other_login).is_success
    assert read_room(client, owner, other["id"])["room"]["online_count"] == 0
    assert read_room(client, owner, first["id"])["room"]["online_count"] == 0
