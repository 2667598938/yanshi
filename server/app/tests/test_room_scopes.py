"""SOC-D05. A seat is not permission to read a person's study archive."""

from datetime import UTC, timedelta

from sqlalchemy import select

from app.models import RoomMember, User
from app.services import presence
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
