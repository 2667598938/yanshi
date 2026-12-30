"""SOC-D05. A seat is not permission to read a person's study archive."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from sqlalchemy import select

from app.models import RoomMember, User
from app.services import presence
from app.services import room as room_service
from app.tests.test_group_v1 import push
from app.tests.test_room import session_record
from app.tests.test_room_sharing import account, admin, join, room
from app.time import utcnow


def state(client, h, rid):
    response = client.get(f"/api/v1/rooms/{rid}", headers=h)
    assert response.is_success, response.text
    return response.json()["data"]


def grant(client, h, rid, *fields, **kwargs):
    settings = state(client, h, rid)["room"]["sharing"]
    return client.put(
        f"/api/v1/rooms/{rid}/sharing",
        headers=h,
        json={"revision": settings["revision"], "fields": fields, "days": 1, **kwargs},
    )


def pair(client):
    ah = admin(client)
    uid, student = account(client, ah, 1)
    r = room(client, ah)
    join(client, student, r)
    return ah, uid, student, r["id"]


def beat(client, student, rid, elapsed, session="study", **kwargs):
    result = client.post(
        "/api/v1/group/presence",
        headers=student,
        json={
            "device_id": "phone",
            "room_id": rid,
            "status": "focusing",
            "subject_name": "数学",
            "focus_elapsed_sec": elapsed,
            **({"focus_session_id": session} if session else {}),
            **kwargs,
        },
    )
    assert result.is_success, result.text


def test_membership_shares_status_only_and_no_personal_history(client):
    ah, uid, student, rid = pair(client)
    with client.app.state.session_factory() as db:
        owner = db.get(User, uid)
        owner.target_school = "尚未发布的院校"
        owner.exam_year = 2028
        db.commit()
    push(
        client,
        student,
        [
            {"id": "plan", "type": "task", "title": "私人计划"},
            session_record("old", 1800),
        ],
    )
    beat(client, student, rid, 90, session=None)
    data = state(client, ah, rid)
    peer = data["members"][1]
    assert peer["online"] and peer["presence"] == {"status": "focusing"}
    assert not set(peer) & {
        "target_school",
        "exam_year",
        "today_sec",
        "week_sec",
        "streak",
        "total_sec",
    }
    assert not any(data["ranking"].values())
    mine = state(client, student, rid)["members"][1]
    assert mine["presence"]["subject_name"] == "数学" and mine["total_sec"] == 1800
    for suffix in ("", "/changes"):
        for query in ({}, {"room_id": rid}):
            response = client.get(
                f"/api/v1/group/members/{uid}/learning{suffix}", params=query, headers=ah
            )
            result = response.json()["data"]
            assert result["items"] == [] and result["cursor"] == 0
            assert "plan" not in response.text and "old" not in response.text


def test_expiring_member_scopes_are_independent_and_confined_to_one_room(client):
    ah, uid, student, rid = pair(client)
    second = room(client, ah, "另一个房间")
    join(client, student, second)
    push(
        client,
        student,
        [
            {"id": "plan", "type": "task", "title": "真题练习", "acceptCriteria": "私人备注"},
            session_record("before", 120, "2026-02-07"),
            session_record("after", 900, "2026-02-09"),
        ],
    )
    beat(client, student, rid, 60, task_client_id="plan")
    revision = state(client, student, rid)["room"]["sharing"]["revision"]
    assert grant(client, student, rid, "subject", "task", "today").is_success
    peer = state(client, ah, rid)["members"][1]
    assert peer["presence"] == {
        "status": "focusing",
        "subject_name": "数学",
        "task_title": "真题练习",
    }
    assert "today_sec" in peer and "week_sec" not in peer
    assert "私人备注" not in str(peer) and "plan" not in str(peer)
    assert "today_sec" not in state(client, ah, second["id"])["members"][1]
    assert grant(client, student, rid, "week", revision=revision).status_code == 409
    assert grant(client, student, rid, "history").status_code == 400
    assert grant(client, student, rid, "mistake").status_code == 400
    assert (
        grant(
            client, student, rid, "history", history_from="2026-02-09", history_to="2026-02-07"
        ).status_code
        == 400
    )
    assert grant(
        client,
        student,
        rid,
        "week",
        "clock",
        "history",
        history_from="2026-02-06",
        history_to="2026-02-07",
    ).is_success
    data = state(client, ah, rid)
    peer = data["members"][1]
    assert peer["history"] == {"from": "2026-02-06", "to": "2026-02-07", "sec": 120}
    assert "week_sec" in peer and "today_sec" not in peer and "streak" not in peer
    assert not any(data["ranking"].values())
    assert peer["presence"]["focus_sec"] >= 60 and "subject_name" not in peer["presence"]
    assert "task_title" not in peer["presence"]
    assert (
        client.get(f"/api/v1/group/members/{uid}/learning?room_id={rid}", headers=ah).json()[
            "data"
        ]["items"]
        == []
    )
    with client.app.state.session_factory() as db:
        m = db.scalar(select(RoomMember).filter_by(room_id=rid, user_id=uid))
        m.share_until = utcnow() - timedelta(seconds=1)
        db.commit()
    expired = state(client, ah, rid)["members"][1]
    assert (
        expired["presence"] == {"status": "focusing"}
        and "week_sec" not in expired
        and "history" not in expired
    )
    assert not state(client, student, rid)["room"]["sharing"]["fields"]


def test_delayed_edit_after_revocation_cannot_restore_sharing(client):
    owner, _, student, rid = pair(client)
    assert grant(
        client, student, rid, "history", "week", history_from="2026-01-01", history_to="2026-01-02"
    ).is_success
    old = state(client, student, rid)["room"]["sharing"]["revision"]
    assert "history" in state(client, owner, rid)["members"][1]
    revoked = grant(client, student, rid, revision=old).json()["data"]
    assert revoked["fields"] == [] and revoked["revision"] != old
    late = grant(client, student, rid, "today", "week", revision=old)
    assert late.status_code == 409 and late.json()["code"] == 40901
    assert state(client, student, rid)["room"]["sharing"] == revoked
    peer = state(client, owner, rid)["members"][1]
    assert not {"today_sec", "week_sec", "history"} & peer.keys()
    assert "status" in peer["presence"]
    assert grant(client, student, rid, "week", revision=revoked["revision"]).is_success
    assert grant(client, student, rid, revision=old).status_code == 409
    peer = state(client, owner, rid)["members"][1]
    assert "week_sec" in peer and "history" not in peer


def test_concurrent_revoke_and_edit_can_only_commit_one_revision(client):
    owner, _, student, rid = pair(client)
    assert grant(client, student, rid, "week").is_success
    revision = state(client, student, rid)["room"]["sharing"]["revision"]
    start = Barrier(2)

    def submit(fields):
        start.wait(timeout=10)
        return client.put(
            f"/api/v1/rooms/{rid}/sharing",
            headers=student,
            json={"revision": revision, "fields": fields, "days": 1},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(submit, fields) for fields in ([], ["today"])]
        responses = [f.result(timeout=20) for f in futures]
    assert sorted(r.status_code for r in responses) == [200, 409]
    winner = next(r.json()["data"] for r in responses if r.is_success)
    current = state(client, student, rid)["room"]["sharing"]
    assert current["revision"] == winner["revision"] != revision
    assert current["fields"] == winner["fields"]
    peer = state(client, owner, rid)["members"][1]
    assert ("today_sec" in peer) == ("today" in winner["fields"])
    assert "week_sec" not in peer


def test_old_scopes_need_reconfirmation_and_cannot_replay_after_rejoining(client):
    ah, uid, student, rid = pair(client)
    with client.app.state.session_factory() as db:
        m = db.scalar(select(RoomMember).filter_by(room_id=rid, user_id=uid))
        m.share_revision = ""
        db.commit()
    assert not state(client, student, rid)["room"]["sharing_confirmed"]
    assert state(client, ah, rid)["members"][1]["presence"] == {"status": "unshared"}
    assert client.get(f"/api/v1/group/members/{uid}/learning", headers=ah).status_code == 404
    path = f"/api/v1/rooms/{rid}"
    assert client.post(
        path + "/sharing/confirm", headers=student, json={"accept_sharing": True}
    ).is_success
    assert grant(client, student, rid, "streak").is_success
    rev = state(client, student, rid)["room"]["sharing"]["revision"]
    assert "streak" in state(client, ah, rid)["members"][1]
    assert client.post(path + "/leave", headers=student).is_success
    join(client, student, state(client, ah, rid)["room"])
    assert grant(client, student, rid, "streak", revision=rev).status_code == 409
    assert "streak" not in state(client, ah, rid)["members"][1]


def test_ranking_requires_a_grant_and_validated_intersecting_focus(client, monkeypatch):
    ah, uid, student, rid = pair(client)
    now = utcnow() - timedelta(minutes=4)
    monkeypatch.setattr(presence, "utcnow", lambda: now)
    beat(client, student, rid, 0)
    now += timedelta(seconds=15)
    assert grant(client, student, rid, "ranking").is_success
    beat(client, student, rid, 15)
    now += timedelta(seconds=30)
    beat(client, student, rid, 45)
    now += timedelta(seconds=10)
    beat(client, student, None, 55)
    now += timedelta(seconds=10)
    beat(client, student, rid, 65)
    now += timedelta(seconds=100)
    beat(client, student, rid, 165)
    now += timedelta(seconds=15)
    beat(client, student, rid, 180)
    assert not state(client, ah, rid)["ranking"]["all"]
    push(client, student, [session_record("study", 180, ended_at=now.replace(tzinfo=UTC))])
    data = state(client, ah, rid)
    assert data["ranking"]["all"] == [{"user_id": uid, "sec": 45}]
    assert "today_sec" not in data["members"][1]
    assert client.put(
        "/api/v1/users/me", headers=student, json={"is_private_mode": True}
    ).is_success
    assert not state(client, ah, rid)["ranking"]["all"]
    assert client.put(
        "/api/v1/users/me", headers=student, json={"is_private_mode": False}
    ).is_success
    assert grant(client, student, rid).is_success
    assert not state(client, ah, rid)["ranking"]["all"]
    assert grant(client, student, rid, "ranking").is_success
    assert not state(client, ah, rid)["ranking"]["all"]


@pytest.mark.parametrize("background_beat", [False, True])
def test_ranking_restarts_after_device_takeover_and_fallback(client, monkeypatch, background_beat):
    ah, uid, student, rid = pair(client)
    assert grant(client, student, rid, "ranking").is_success
    start = utcnow() - timedelta(minutes=2)
    monkeypatch.setattr(presence, "utcnow", lambda: start + timedelta(seconds=sec))
    # Neither a background heartbeat nor the phone's older primary sample can
    # anchor the return to the phone.
    for sec, device in [(0, "phone"), (10, "phone"), (15, "laptop"), (25, "laptop")]:
        beat(client, student, rid, sec, device_id=device)
    if background_beat:
        sec = 30
        beat(client, student, rid, sec)
    sec = 35
    beat(client, student, None, sec, device_id="laptop", status="offline")
    for sec in (40, 50):
        beat(client, student, rid, sec)
    end = (start + timedelta(seconds=50)).replace(tzinfo=UTC)
    push(client, student, [session_record("study", 50, ended_at=end)])
    assert state(client, ah, rid)["ranking"]["all"] == [{"user_id": uid, "sec": 30}]


def test_private_mode_between_heartbeats_interrupts_ranking(client, monkeypatch):
    ah, uid, student, rid = pair(client)
    assert grant(client, student, rid, "ranking").is_success
    now = utcnow() - timedelta(minutes=2)
    monkeypatch.setattr(presence, "utcnow", lambda: now)
    beat(client, student, rid, 0)
    now += timedelta(seconds=10)
    beat(client, student, rid, 10)
    assert client.put("/api/v1/users/me", headers=student, json={"privacy_mode": True}).is_success
    assert state(client, ah, rid)["members"][1]["presence"] == {"status": "private"}
    assert client.put(
        "/api/v1/users/me", headers=student, json={"is_private_mode": False}
    ).is_success
    now += timedelta(seconds=20)
    beat(client, student, rid, 30)
    now += timedelta(seconds=10)
    beat(client, student, rid, 40)
    push(client, student, [session_record("study", 40, ended_at=now.replace(tzinfo=UTC))])
    assert state(client, ah, rid)["ranking"]["all"] == [{"user_id": uid, "sec": 20}]


def test_kick_and_rejoin_cannot_restore_devices_or_rank(client, monkeypatch):
    ah, uid, student, rid = pair(client)
    assert grant(client, student, rid, "ranking", "subject").is_success
    now = utcnow() - timedelta(minutes=1)
    monkeypatch.setattr(presence, "utcnow", lambda: now)
    beat(client, student, rid, 0)
    now += timedelta(seconds=10)
    beat(client, student, rid, 10)
    old = state(client, student, rid)["room"]["sharing"]["revision"]
    assert client.delete(f"/api/v1/rooms/{rid}/members/{uid}", headers=ah).is_success
    join(client, student, state(client, ah, rid)["room"])
    assert not state(client, student, rid)["room"]["sharing"]["fields"]
    assert grant(client, student, rid, "subject", revision=old).status_code == 409
    assert grant(client, student, rid, "ranking", "subject").is_success
    # Another tab outside the room must not re-project the previous visit.
    beat(client, student, None, 0, device_id="laptop", status="idle")
    assert state(client, ah, rid)["members"][1]["presence"] == {"status": "unknown"}
    cards = client.get("/api/v1/group/members", headers=ah).json()["data"]
    assert next(row for row in cards if row["id"] == uid)["roomId"] is None
    now += timedelta(seconds=20)
    beat(client, student, rid, 30)
    now += timedelta(seconds=10)
    beat(client, student, rid, 40)
    push(client, student, [session_record("study", 40, ended_at=now.replace(tzinfo=UTC))])
    assert state(client, ah, rid)["ranking"]["all"] == [{"user_id": uid, "sec": 10}]


def test_own_grant_lifetime_is_independent_of_room_cache_and_peers(client):
    ah, uid, student, rid = pair(client)
    assert grant(client, ah, rid, "today").is_success
    assert grant(
        client, student, rid, "history", history_from="2026-01-01", history_to="2026-01-02"
    ).is_success
    with client.app.state.session_factory() as db:
        member = db.scalar(select(RoomMember).filter_by(room_id=rid, user_id=uid))
        member.share_until = utcnow() + timedelta(seconds=10)
        db.commit()
        viewer = state(client, ah, rid)
        assert 0 < viewer["sharing_ttl_ms"] <= 10000
        assert viewer["room"]["sharing"]["remaining_ms"] > 15000
        assert all("remaining_ms" not in row and "sharing" not in row for row in viewer["members"])
        own = state(client, student, rid)
        assert 0 < own["room"]["sharing"]["remaining_ms"] <= 10000
        assert "history" in own["members"][1]
        member.share_until = utcnow() - timedelta(seconds=1)
        db.commit()
    expired = state(client, student, rid)
    assert expired["room"]["sharing"]["remaining_ms"] is None
    assert expired["room"]["sharing"]["fields"] == []
    assert "history" not in expired["members"][1]
    assert "today_sec" in expired["members"][1]
    assert expired["sharing_ttl_ms"] == 15000


def test_expired_form_cannot_silently_renew_old_fields(client):
    ah, _, student, rid = pair(client)
    assert grant(client, student, rid, "week").is_success
    old = state(client, student, rid)["room"]["sharing"]["revision"]
    with client.app.state.session_factory() as db:
        m = db.scalar(select(RoomMember).filter_by(room_id=rid, share_revision=old))
        m.share_until = utcnow() + timedelta(seconds=5)
        db.commit()
        assert 0 < state(client, ah, rid)["sharing_ttl_ms"] <= 5000
        m.share_until = utcnow() - timedelta(seconds=1)
        db.commit()
    assert grant(client, student, rid, "week", "subject", revision=old).status_code == 409
    assert state(client, ah, rid)["sharing_ttl_ms"] is None
    assert "week_sec" not in state(client, ah, rid)["members"][1]
    assert grant(client, student, rid, "subject").is_success
    assert state(client, student, rid)["room"]["sharing"]["fields"] == ["subject"]


def test_ranking_clips_cross_midnight_focus_at_beijing_monday(client, monkeypatch):
    ah, uid, student, rid = pair(client)
    assert grant(client, student, rid, "ranking").is_success
    now = datetime(2026, 1, 11, 15, 59, 40)  # Sunday, 23:59:40 in Beijing
    monkeypatch.setattr(presence, "utcnow", lambda: now)
    monkeypatch.setattr(room_service, "_cn_bounds", lambda: ("2026-01-12", "2026-01-12"))
    beat(client, student, rid, 0)
    now += timedelta(seconds=35)
    beat(client, student, rid, 35)
    push(client, student, [session_record("study", 35, ended_at=now.replace(tzinfo=UTC))])
    boards = state(client, ah, rid)["ranking"]
    assert boards["today"] == boards["week"] == [{"user_id": uid, "sec": 15}]
    assert boards["all"] == [{"user_id": uid, "sec": 35}]


@pytest.mark.parametrize(
    "second_start,actual,credited",
    [
        (0, 30, [30, 0]),  # The new controller replayed the first 30 seconds.
        (20, 50, [30, 20]),  # Only part of the next sample is new.
        (30, 60, [30, 30]),  # Normal continuous elapsed time across the takeover.
        (30, 40, [30, 10]),  # A late session fact reports additional paused time.
    ],
)
def test_one_session_has_one_budget_across_rooms_and_controllers(
    client, monkeypatch, second_start, actual, credited
):
    from app.models import SessionFact

    owner, uid, user, first = pair(client)
    other = room(client, owner, "另一间")
    join(client, user, other)
    # Visit the newer membership first. Room order must not decide attribution.
    rooms = [other["id"], first]
    start = utcnow() - timedelta(seconds=120)
    monkeypatch.setattr(presence, "utcnow", lambda: start + timedelta(seconds=sec))
    for index, (device, elapsed) in enumerate([("phone", 0), ("pc", second_start)]):
        sec = index * 40
        rid = rooms[index]
        assert grant(client, user, rid, "ranking").is_success
        revision = state(client, user, rid)["room"]["sharing"]["revision"]
        beat(
            client,
            user,
            rid,
            elapsed,
            device_id=device,
            position_epoch=index,
            position_seq=1,
            position_action="enter",
            sharing_revision=revision,
        )
        sec += 30
        beat(
            client,
            user,
            rid,
            elapsed + 30,
            device_id=device,
            position_epoch=index + 1,
            position_seq=2,
        )
    assert all(not state(client, owner, rid)["ranking"]["all"] for rid in rooms)
    record = session_record(
        "study", 70, ended_at=(start + timedelta(seconds=70)).replace(tzinfo=UTC)
    )
    record.update(pauseAccum=(70 - actual) * 1000, actualSec=actual)
    push(client, user, [record])
    with client.app.state.session_factory() as db:
        assert db.get(SessionFact, (uid, "study")).actual_sec == actual

    def seconds(rid):
        ranking = state(client, owner, rid)["ranking"]
        return sum(item["sec"] for item in ranking["all"] if item["user_id"] == uid)

    assert [seconds(rid) for rid in rooms] == credited
    if second_start < 30:
        # Revoking the first grant removes its intervals. Replayed samples must
        # not have been persisted in the second room in the first place.
        assert grant(client, user, rooms[0]).is_success
        assert [seconds(rid) for rid in rooms] == [0, credited[1]]


def test_historical_overlapping_room_intervals_count_once_per_account(client):
    from app.models import RoomFocusInterval

    owner, uid, user, first = pair(client)
    other = room(client, owner, "第二个房间")
    join(client, user, other)
    peer_id, peer = account(client, owner, 2)
    join(client, peer, other)
    for h, rid in [(user, first), (user, other["id"]), (peer, other["id"])]:
        assert grant(client, h, rid, "ranking").is_success
    end = (utcnow() - timedelta(seconds=10)).replace(tzinfo=UTC)
    record = session_record("same-id", 90, ended_at=end)
    for h in [user, peer]:
        push(client, h, [dict(record)])
    start = record["startedAt"]
    with client.app.state.session_factory() as db:
        for who, rid, left, right in [
            (uid, first, 0, 45),
            (uid, other["id"], 30, 60),
            (peer_id, other["id"], 0, 60),
        ]:
            member = db.scalar(
                select(RoomMember.id).where(RoomMember.user_id == who, RoomMember.room_id == rid)
            )
            db.add(
                RoomFocusInterval(
                    member_id=member,
                    session_id="same-id",
                    start_ms=start + left * 1000,
                    end_ms=start + right * 1000,
                )
            )
        db.commit()
    assert state(client, owner, first)["ranking"]["all"] == [{"user_id": uid, "sec": 45}]
    expected = [
        {"user_id": peer_id, "sec": 60},
        {"user_id": uid, "sec": 15},
    ]
    assert state(client, owner, other["id"])["ranking"]["all"] == expected
    # The second viewer sees the same attribution but has no access to the first room.
    assert state(client, peer, other["id"])["ranking"]["all"] == expected
    assert client.get(f"/api/v1/rooms/{first}", headers=peer).status_code == 403
