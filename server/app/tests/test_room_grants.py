"""SOC-D05 · 最低共享、时间边界、版本与撤回。"""

from datetime import timedelta

from sqlalchemy import select

from app.models import Audit, LearningRecord
from app.tests.test_group_incremental import change
from app.tests.test_group_v1 import push
from app.tests.test_room_sharing import account, admin, join, room
from app.time import utcnow


def grant(client, owner, rid, fields, **options):
    path = f"/api/v1/rooms/{rid}/sharing"
    response = client.get(path, headers=owner)
    assert response.status_code == 200, response.text
    revision = response.json()["data"]["revision"]
    result = client.put(
        path, headers=owner, json=dict(revision=revision, fields=fields, confirmed=True, **options)
    )
    assert result.status_code == 200, result.text
    return result.json()["data"]


def pair(client):
    a = admin(client)
    _, b = account(client, a, 1)
    r = room(client, a)
    join(client, b, r)
    return a, b, r


BASE = "/api/v1/group/members/1/learning"


def items(client, h, path=BASE, **params):
    res = client.get(path, headers=h, params=params)
    assert res.status_code == 200, res.text
    return res.json()["data"]["items"]


def test_minimal_membership_never_grants_history_or_delta(client):
    a, b, _ = pair(client)
    push(client, a, [{"id": "hidden", "type": "task", "title": "仅本人"}])
    assert items(client, b) == []
    assert items(client, b, BASE + "/changes") == []
    assert len(items(client, a)) == 1


def test_no_implicit_profile_timer_or_leaderboard(client):
    a, b, r = pair(client)
    client.post(
        f"/api/v1/rooms/{r['id']}/heartbeat",
        headers=a,
        json={"status": "focusing", "subject_name": "数学"},
    )
    state = client.get(f"/api/v1/rooms/{r['id']}", headers=b).json()["data"]
    peer = next(m for m in state["members"] if m["user_id"] == 1)
    assert "today_sec" not in peer and "target_school" not in peer
    assert "subject_name" not in peer["presence"] and "focus_started_at" not in peer["presence"]
    assert all(p["user_id"] != 1 for rank in state["ranking"].values() for p in rank)


def test_grant_scope_time_revision_and_revocation(client):
    a, b, r = pair(client)
    other = room(client, a, "另一个房间")
    join(client, b, other)
    push(client, a, [{"id": "old", "type": "task", "title": "旧任务"}])
    scope = grant(client, a, r["id"], ["task_title"])
    task = {"id": "new", "type": "task", "title": "新任务", "estimatedMin": 45, "subjectId": "math"}
    push(client, a, [task])
    change(client, a, "old", 1, {"id": "old", "type": "task", "title": "旧任务修改"})
    allowed = [{"type": "task", "id": "new", "title": "新任务"}]
    assert items(client, b) == allowed
    assert items(client, b, room_id=r["id"]) == allowed
    assert items(client, b, room_id=other["id"]) == []
    assert items(client, b, BASE + "/changes") == [{"id": "new", "record": allowed[0]}]
    revoked = grant(client, a, r["id"], [])
    assert revoked["revision"] != scope["revision"]
    assert items(client, b) == items(client, b, BASE + "/changes") == []
    path = f"/api/v1/rooms/{r['id']}/sharing"
    stale = client.put(
        path,
        headers=a,
        json={"fields": ["task_title"], "revision": scope["revision"], "confirmed": True},
    )
    assert stale.status_code == 409
    with client.app.state.session_factory() as db:
        assert list(
            db.scalars(
                select(Audit.action).where(Audit.action.like("room.share.%")).order_by(Audit.id)
            )
        ) == ["room.share.grant", "room.share.revoke"]


def test_explicit_bounded_history_excludes_unknown_and_offline_old_records(client):
    a, b, r = pair(client)
    push(client, a, [{"id": k, "type": "task", "title": k} for k in ("old", "inside", "unknown")])
    now = utcnow()
    with client.app.state.session_factory() as db:
        for key, stamp in [
            ("old", now - timedelta(days=9)),
            ("inside", now - timedelta(days=3)),
            ("unknown", None),
        ]:
            db.get(LearningRecord, (1, key)).share_origin_at = stamp
        db.commit()
    grant(
        client,
        a,
        r["id"],
        ["task_title"],
        history_from=(now - timedelta(days=4)).isoformat() + "Z",
        history_to=(now - timedelta(days=2)).isoformat() + "Z",
    )
    push(
        client,
        a,
        [{"id": "offline", "type": "task", "title": "离线补传", "createdAt": 1767225600000}],
    )
    assert [x["id"] for x in items(client, b)] == ["inside"]
    assert [x["id"] for x in items(client, b, BASE + "/changes")] == ["inside"]


def test_rejoin_and_transfer_dont_inherit_another_members_grant(client):
    a, b, r = pair(client)
    rid = r["id"]
    grant(client, a, rid, ["task_title"])
    push(client, a, [{"id": "before", "type": "task", "title": "重进前"}])
    assert len(items(client, b)) == 1
    assert client.post(f"/api/v1/rooms/{rid}/leave", headers=b).status_code == 200
    join(client, b, client.get(f"/api/v1/rooms/{rid}", headers=a).json()["data"]["room"])
    assert items(client, b) == []
    push(client, a, [{"id": "after", "type": "task", "title": "重进后"}])
    assert [x["id"] for x in items(client, b)] == ["after"]
    recipient = client.get("/api/v1/auth/me", headers=b).json()["data"]["id"]
    path = f"/api/v1/rooms/{rid}/transfers"
    tid = client.post(path, headers=a, json={"recipient_id": recipient}).json()["data"]["id"]
    assert client.post(f"{path}/{tid}/accept", headers=b, json={"revision": 1}).status_code == 200
    push(client, b, [{"id": "own", "type": "task", "title": "接任者"}])
    assert items(client, a, f"/api/v1/group/members/{recipient}/learning") == []
    assert [x["id"] for x in items(client, b)] == ["after"]


def test_reject_unknown_fields_missing_consent_and_invalid_bounds(client):
    a, _, r = pair(client)
    path = f"/api/v1/rooms/{r['id']}/sharing"
    state = client.get(path, headers=a).json()["data"]
    base = dict(revision=state["revision"], fields=["task_title"], confirmed=True)
    for bad in [
        {"confirmed": False},
        {"fields": ["ai"]},
        {"history_to": "2030-01-01T00:00:00Z"},
        {"user_id": 1},
        {"history_from": "2020-01-01", "history_to": "2020-01-02"},
    ]:
        assert client.put(path, headers=a, json=base | bad).status_code == 400
    assert client.get(path, headers=a).json()["data"] == state


def test_mistake_revision_and_separate_image_access(client):
    from app.tests.test_attachment import upload

    a, b, r = pair(client)
    key = upload(client, "/api/v1/attachments/image", a, "mistake").json()["data"]["key"]
    task = {"type": "mistake", "id": "wrong", "images": [key], "content": "旧题"}
    push(client, a, [task])

    def image():
        return client.get("/api/v1/attachments/view", headers=b, params={"key": key}).status_code

    path = f"/api/v1/rooms/{r['id']}/sharing/mistakes"
    assert items(client, b, path) == []
    assert items(client, a, path) == [{"id": "wrong", "revision": 1, "title": "旧题"}]
    choice = {"id": "wrong", "revision": 1}
    grant(client, a, r["id"], [], mistakes=[choice])
    assert items(client, b) == [{"type": "mistake", "id": "wrong", "content": "旧题"}]
    assert image() == 404
    grant(client, a, r["id"], [], mistakes=[choice | {"images": True}])
    assert image() == 200
    change(client, a, "wrong", 1, task | {"content": "新题"})
    assert image() == 404
    assert items(client, b) == items(client, b, BASE + "/changes") == []
    assert client.get(BASE + "/changes", headers=b).json()["data"]["reset"]


def test_same_revision_race_and_audit_rollback(client, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from app.errors import ApiError
    from app.modules.rooms.services import sharing

    a, _, r = pair(client)
    path = f"/api/v1/rooms/{r['id']}/sharing"
    revision = client.get(path, headers=a).json()["data"]["revision"]
    gate = Barrier(2)

    def write(field):
        gate.wait(timeout=10)
        return client.put(
            path, headers=a, json={"revision": revision, "fields": [field], "confirmed": True}
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(write, ["subject", "task_title"])) == [200, 409]
    before = client.get(path, headers=a).json()["data"]

    def fail(*args, **kwargs):
        raise ApiError(409, 40901, "审计失败")

    monkeypatch.setattr(sharing, "audit", fail)
    assert (
        client.put(
            path, headers=a, json={"revision": before["revision"], "fields": [], "confirmed": True}
        ).status_code
        == 409
    )
    assert client.get(path, headers=a).json()["data"] == before


def test_expiry_and_independent_ranking(client, monkeypatch):
    from app.modules.rooms.services import sharing

    a, b, r = pair(client)
    path = f"/api/v1/rooms/{r['id']}"

    def state():
        return client.get(path, headers=b).json()["data"]

    grant(client, a, r["id"], ["today_sec"])
    assert "today_sec" in next(m for m in state()["members"] if m["user_id"] == 1)
    assert 1 not in [x["user_id"] for x in state()["ranking"]["today"]]
    grant(
        client,
        a,
        r["id"],
        ["ranking", "today_sec", "task_title"],
        expires_at=(utcnow() + timedelta(minutes=5)).isoformat() + "Z",
    )
    push(client, a, [{"id": "new", "type": "task", "title": "新任务"}])
    assert 1 in [x["user_id"] for x in state()["ranking"]["today"]]
    assert 1 not in [x["user_id"] for x in state()["ranking"]["week"]]
    assert len(items(client, b)) == 1
    monkeypatch.setattr(sharing, "utcnow", lambda: utcnow() + timedelta(minutes=10))
    assert items(client, b) == []


def test_deleted_offline_history_does_not_leak_identifier(client):
    a, b, r = pair(client)
    grant(client, a, r["id"], ["task_title"])
    push(
        client,
        a,
        [{"id": "sensitive", "type": "task", "title": "补录", "createdAt": 1767225600000}],
    )
    assert items(client, b) == []
    change(client, a, "sensitive", 1, None)
    assert items(client, b, BASE + "/changes") == []


def test_revoke_during_page_projection(client, monkeypatch):
    """快照及增量在读取授权后、序列化返回前发生撤权。"""
    from app.modules.rooms.services import group

    a, b, r = pair(client)
    original = group._project_page
    rid = r["id"]
    results = []

    def withdraw(*args):
        projected = original(*args)
        assert projected
        grant(client, a, rid, [])
        return projected

    monkeypatch.setattr(group, "_project_page", withdraw)
    for index, url in enumerate((BASE, BASE + "/changes")):
        grant(client, a, rid, ["task_title"])
        push(client, a, [{"type": "task", "id": f"sensitive-{index}", "title": "仅供授权成员"}])
        response = client.get(url, headers=b, params={"room_id": rid})
        assert response.status_code == 200
        results.append(response.json()["data"])
    assert [data["items"] for data in results] == [[], []]
    assert results[0]["next"] is None and not results[1]["has_more"]
    assert results[1]["reset"] is True
    assert all(not data["cursor"] for data in results)
