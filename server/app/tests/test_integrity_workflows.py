import uuid
from datetime import UTC, datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import LearningRecord, SessionFact
from app.tests.test_sync import headers


def send(c, h, rows):
    return c.post(
        "/api/v1/sync/commands",
        headers=h,
        json={
            "operationId": uuid.uuid4().hex,
            "changes": [{"id": r["id"], "expectedRevision": 0, "record": r} for r in rows],
        },
    )


def record(key="valid"):
    end = int(datetime.now(UTC).timestamp() * 1000)
    return {
        "id": key,
        "type": "session",
        "mode": "timer",
        "status": "done",
        "startedAt": end - 1500000,
        "endedAt": end,
        "plannedMin": 25,
        "pauseAccum": 0,
        "actualSec": 999999,
        "date": "1999-01-01",
    }


def test_invalid_session_never_enters_storage(client):
    h = headers(client)
    rows = [
        {"id": "missing", "type": "session", "actualSec": 999999},
        {**record("old"), "startedAt": 1700000000000},
        {**record("bad"), "endedAt": 0},
    ]
    for r in rows:
        assert send(client, h, [r]).status_code == 422
    with client.app.state.session_factory() as db:
        assert all(db.get(LearningRecord, (1, r["id"])) is None for r in rows)


def test_duration_date_and_database_constraints(client):
    h = headers(client)
    response = send(client, h, [record()])
    assert response.status_code == 200, response.text
    r = response.json()["data"]["changed"][0]["record"]
    assert r["actualSec"] == 1500 and r["date"] != "1999-01-01"
    with client.app.state.session_factory() as db:
        assert db.get(SessionFact, (1, "valid")).actual_sec == 1500
        with pytest.raises(IntegrityError):
            db.add(
                SessionFact(
                    user_id=1,
                    record_id="direct",
                    started_at=0,
                    ended_at=1,
                    actual_sec=999999,
                    study_date="1999-01-01",
                )
            )
            db.commit()


def test_180_minute_countdown_is_completed_not_timeout(client):
    h = headers(client)
    end = int(datetime.now(UTC).timestamp() * 1000)
    row = {
        **record("full-180"),
        "startedAt": end - 180 * 60 * 1000,
        "endedAt": end,
        "plannedMin": 180,
        "actualSec": 10800,
    }
    response = send(client, h, [row])
    assert response.status_code == 200, response.text
    clean = response.json()["data"]["changed"][0]["record"]
    assert clean["actualSec"] == 10800
    assert clean["status"] == "done"
    assert clean["end_reason"] == "completed"


def test_overlap_retained_but_not_counted(client):
    h = headers(client)
    a = record("overlap-a")
    response = send(client, h, [a, {**a, "id": "overlap-b"}])
    assert response.status_code == 200, response.text
    assert all(
        r["record"]["conflict_flag"] and r["record"]["actualSec"] == 0
        for r in response.json()["data"]["changed"]
    )
    with client.app.state.session_factory() as db:
        assert all(
            db.get(LearningRecord, (1, k)).deleted == 0 and db.get(SessionFact, (1, k)).conflict
            for k in ["overlap-a", "overlap-b"]
        )

    from app.modules.ai.services.ai_context import account_context

    with client.app.state.session_factory() as db:
        assert account_context(db, 1)["session_issues"]["excluded"] == 2


def _window(start_hour, end_hour, key):
    day = datetime(2026, 10, 26, tzinfo=UTC)
    return {
        **record(key),
        "plannedMin": 180,
        "startedAt": int((day.timestamp() + start_hour * 3600) * 1000),
        "endedAt": int((day.timestamp() + end_hour * 3600) * 1000),
        "actualSec": int((end_hour - start_hour) * 3600),
    }


def test_chained_overlap_can_keep_non_overlapping_records_and_drop_bridge(client):
    h = headers(client)
    rows = [
        _window(0, 2, "chain-a"),
        _window(1, 3, "chain-b"),
        _window(2.5, 4, "chain-c"),
    ]
    assert send(client, h, rows).status_code == 200
    conflicts = client.get("/api/v1/timer/conflicts", headers=h).json()["data"]
    group = conflicts["groups"][0]
    assert len(group["items"]) == 3
    versions = {i["id"]: i["revision"] for i in group["items"]}

    # A 与 B、B 与 C 重叠，A 与 C 不重叠：允许保留 A+C，仅放弃 B。
    resolved = client.post(
        "/api/v1/timer/resolve",
        headers=h,
        json={
            "group_id": group["id"],
            "keep_ids": ["chain-a", "chain-c"],
            "versions": versions,
            "confirmed": True,
        },
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["data"] == {"deleted": 1, "kept": ["chain-a", "chain-c"]}
    with client.app.state.session_factory() as db:
        assert db.get(LearningRecord, (1, "chain-a")).deleted == 0
        assert db.get(LearningRecord, (1, "chain-c")).deleted == 0
        assert db.get(LearningRecord, (1, "chain-b")).deleted == 1
        assert db.get(SessionFact, (1, "chain-a")).conflict is False
        assert db.get(SessionFact, (1, "chain-c")).conflict is False
    assert client.get("/api/v1/timer/conflicts", headers=h).json()["data"]["groups"] == []


def test_resolve_rejects_keep_set_that_still_overlaps(client):
    h = headers(client)
    rows = [
        _window(0, 2, "reject-a"),
        _window(1, 3, "reject-b"),
        _window(2.5, 4, "reject-c"),
    ]
    assert send(client, h, rows).status_code == 200
    group = client.get("/api/v1/timer/conflicts", headers=h).json()["data"]["groups"][0]
    versions = {i["id"]: i["revision"] for i in group["items"]}
    response = client.post(
        "/api/v1/timer/resolve",
        headers=h,
        json={
            "group_id": group["id"],
            "keep_ids": ["reject-a", "reject-b"],
            "versions": versions,
            "confirmed": True,
        },
    )
    assert response.status_code == 400
    with client.app.state.session_factory() as db:
        assert all(
            db.get(LearningRecord, (1, key)).deleted == 0
            for key in ["reject-a", "reject-b", "reject-c"]
        )


def test_global_lease_excludes_second_device_and_release_is_scoped(client):
    h = headers(client)
    a = record()
    body = {
        "session_id": "lease-a",
        "device_id": "desktop",
        "started_at": a["startedAt"],
    }
    assert client.post("/api/v1/timer/start", headers=h, json=body).status_code == 200
    assert client.post("/api/v1/timer/start", headers=h, json=body).status_code == 200
    peer = {**body, "session_id": "lease-b", "device_id": "phone"}
    denied = client.post("/api/v1/timer/start", headers=h, json=peer)
    assert denied.status_code == 409
    assert denied.json()["data"]["current"]["session_id"] == "lease-a"
    assert client.post("/api/v1/timer/release", headers=h, json=peer).status_code == 200
    assert client.get("/api/v1/timer/current", headers=h).json()["data"]["session_id"] == "lease-a"
    assert client.post("/api/v1/timer/release", headers=h, json=body).status_code == 200
    assert client.post("/api/v1/timer/start", headers=h, json=peer).status_code == 200


def test_overlap_resolution_needs_confirmation_and_unchanged_versions(client):
    h = headers(client)
    a = record("resolve-a")
    assert send(client, h, [a, {**a, "id": "resolve-b"}]).status_code == 200
    data = client.get("/api/v1/timer/conflicts", headers=h).json()["data"]
    group = data["groups"][0]
    body = {
        "group_id": group["id"],
        "keep_id": "resolve-a",
        "versions": {i["id"]: i["revision"] for i in group["items"]},
        "confirmed": False,
    }
    assert client.post("/api/v1/timer/resolve", headers=h, json=body).status_code == 400
    assert (
        client.post(
            "/api/v1/timer/resolve",
            headers=h,
            json={**body, "confirmed": True, "versions": {}},
        ).status_code
        == 409
    )
    result = client.post("/api/v1/timer/resolve", headers=h, json={**body, "confirmed": True})
    assert result.status_code == 200, result.text
    rows = client.get("/api/v1/sync/records", headers=h).json()["data"]["records"]
    by = {r["id"]: r for r in rows}
    assert (
        by["resolve-a"]["record"]["actualSec"] == 1500
        and not by["resolve-a"]["record"]["conflict_flag"]
    )
    assert by["resolve-b"]["record"] is None
    assert not client.get("/api/v1/timer/conflicts", headers=h).json()["data"]["groups"]


def test_closed_platform_ignores_environment_key_and_keeps_history_readable(client):
    h = headers(client)
    client.app.state.settings.volc_api_key = "must-not-be-used"
    client.put(
        "/api/v1/admin/members/1",
        headers=h,
        json={"vip_action": "grant", "vip_days": 30, "note": "owner test"},
    )
    assert not client.get("/api/v1/ai/enabled", headers=h).json()["data"]["enabled"]
    response = client.post("/api/v1/ai/chat", headers=h, json={"content": "不应使用平台Key"})
    assert (response.status_code, response.json()["code"]) == (409, 40920)
    assert client.get("/api/v1/ai/conversations", headers=h).status_code == 200


def test_two_devices_racing_for_global_timer_have_exactly_one_winner(client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    h = headers(client)
    gate = Barrier(2)
    started = record()["startedAt"]

    def claim(i):
        gate.wait(timeout=5)
        return client.post(
            "/api/v1/timer/start",
            headers=h,
            json={
                "session_id": f"concurrent-{i}",
                "device_id": f"device-{i}",
                "started_at": started,
            },
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(claim, range(2)))
    assert sorted(codes) == [200, 409]


def test_expired_timer_can_recover_but_old_device_cannot_release_new_lease(client, monkeypatch):
    from datetime import timedelta

    from app.time import utcnow

    h = headers(client)
    now = utcnow()
    a = {
        "session_id": "expired",
        "device_id": "old",
        "started_at": record()["startedAt"],
    }
    assert client.post("/api/v1/timer/start", headers=h, json=a).status_code == 200
    monkeypatch.setattr(
        "app.modules.study.routes.timer.utcnow", lambda: now + timedelta(seconds=130)
    )
    b = {**a, "session_id": "recovered", "device_id": "new"}
    assert client.post("/api/v1/timer/start", headers=h, json=b).status_code == 200
    assert client.put("/api/v1/timer/heartbeat", headers=h, json=a).status_code == 409
    client.post("/api/v1/timer/release", headers=h, json=a)
    assert (
        client.get("/api/v1/timer/current", headers=h).json()["data"]["session_id"] == "recovered"
    )


def test_stale_lease_timestamp_cannot_overwrite_or_release_and_sync_closes_lease(client):
    h = headers(client)
    a = record("new-lease")
    timer = "/api/v1/timer/"
    body = {"session_id": a["id"], "device_id": "desktop", "started_at": a["startedAt"]}
    stale = dict(body, started_at=body["started_at"] - 1)
    assert client.post(timer + "start", headers=h, json=body).status_code == 200
    assert client.post(timer + "start", headers=h, json=stale).status_code == 409
    assert client.post(timer + "release", headers=h, json=stale).status_code == 200
    assert client.put(timer + "heartbeat", headers=h, json=body).status_code == 200
    assert send(client, h, [a]).status_code == 200
    assert client.get(timer + "current", headers=h).json()["data"] is None
    assert client.put(timer + "heartbeat", headers=h, json=body).status_code == 409
    assert client.post(timer + "start", headers=h, json=body).status_code == 409


def offline_overlap_records():
    """Four adjacent sessions on one device and a single long timer on another."""
    base = record("s_99999999999999")
    start = base["endedAt"] - 100 * 60_000
    sessions = [
        {
            **base,
            "id": f"s_{i:014d}",
            "startedAt": start + i * 1_500_000,
            "endedAt": start + (i + 1) * 1_500_000,
        }
        for i in range(4)
    ]
    return [*sessions, {**base, "startedAt": start, "plannedMin": 100}]


def test_resolve_offline_group_is_atomic_and_fits_operation_key(client, monkeypatch):
    from sqlalchemy import select

    from app.models import Audit, LearningOperation
    from app.models.v3 import StarEvent
    from app.modules.sync.services import sync
    from app.tests.test_attachment import register_friend

    admin = headers(client)
    owner = register_friend(client, admin, "learner@test.invalid", "复习")
    rows = offline_overlap_records()
    assert send(client, owner, rows).status_code == 200
    initial = client.get("/api/v1/sync/records", headers=owner).json()["data"]
    assert all(item["record"]["actualSec"] == 0 for item in initial["records"])
    url = "/api/v1/timer/resolve"
    (group,) = client.get("/api/v1/timer/conflicts", headers=owner).json()["data"]["groups"]
    keep = [r["id"] for r in rows[:-1]]
    body = {
        "group_id": group["id"],
        "keep_ids": keep,
        "versions": {i["id"]: i["revision"] for i in group["items"]},
        "confirmed": True,
    }
    assert client.post(url, json=body).status_code == 401
    assert client.post(url, headers=admin, json=body).status_code == 409
    with monkeypatch.context() as mp:
        mp.setattr(sync, "MAX_OPERATIONS", 1)
        assert client.post(url, headers=owner, json=body).status_code == 413
    unchanged = client.get("/api/v1/sync/records", headers=owner).json()["data"]
    assert unchanged["records"] == initial["records"]
    assert unchanged["cursor"] == initial["cursor"]

    result = client.post(url, headers=owner, json=body)
    assert result.status_code == 200
    assert result.json()["data"] == {"kept": keep, "deleted": 1}
    assert client.post(url, headers=owner, json=body).status_code == 409
    delta = client.get(f"/api/v1/sync/records?since={initial['cursor']}", headers=owner)
    by_id = {r["id"]: r for r in delta.json()["data"]["records"]}
    assert set(by_id) == set(body["versions"])
    assert all(r["revision"] == 2 for r in by_id.values())
    assert by_id[rows[-1]["id"]]["record"] is None
    assert all(by_id[key]["record"]["actualSec"] == 1500 for key in keep)
    with client.app.state.session_factory() as db:
        events = db.scalars(select(StarEvent.ref).where(StarEvent.source == "focus")).all()
        assert sorted(events) == keep
        audits = db.scalars(select(Audit).where(Audit.action == "timer.resolve_overlap")).all()
        assert len(audits) == 1
        keys = db.scalars(select(LearningOperation.operation_id)).all()
        assert len(keys) == 2
        assert max(map(len, keys)) <= LearningOperation.operation_id.type.length


def test_overlap_key_accounts_for_entire_selection_and_all_versions():
    from app.modules.study.services.records import overlap_operation_id

    ids = [f"{n:0500d}" for n in range(200)]
    versions = dict.fromkeys(ids, 1) | {"bridge": 2}
    key = overlap_operation_id("group", versions, ids)
    assert len(key) <= 100
    assert key == overlap_operation_id("group", dict(reversed(versions.items())), ids[::-1])
    assert key != overlap_operation_id("group", {**versions, ids[-1]: 2}, ids)
    assert key != overlap_operation_id("group", versions, ids[:-1])


def test_stale_offline_batch_cannot_settle_a_reused_timer_id(client):
    h = headers(client)
    current = record("recovered-clock")
    url = "/api/v1/timer/"
    lease = {"session_id": current["id"], "device_id": "phone", "started_at": current["startedAt"]}
    assert client.post(url + "start", headers=h, json=lease).status_code == 200
    stale = dict(current, startedAt=current["startedAt"] - 60000)
    task = {"id": "offline-task", "type": "task", "title": "离线任务"}
    for value in (stale, dict(task, id=current["id"]), None):
        response = client.post(
            "/api/v1/sync/commands",
            headers=h,
            json={
                "operationId": "retry-the-same-batch",
                "changes": [
                    {"id": task["id"], "record": task, "expectedRevision": 0},
                    {"id": current["id"], "record": value, "expectedRevision": 0},
                ],
            },
        )
        assert response.status_code == 409, response.text
        assert response.json()["code"] == 40920
        assert client.put(url + "heartbeat", headers=h, json=lease).status_code == 200
        assert not client.get("/api/v1/sync/records", headers=h).json()["data"]["records"]
    assert send(client, h, [task, current]).status_code == 200
    assert client.get(url + "current", headers=h).json()["data"] is None
