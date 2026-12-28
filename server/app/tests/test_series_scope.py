"""PLAN-D05 锁定系列范围、计时事实、离线冲突与模板采纳版本。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from app.tests.test_attachment import register_friend
from app.tests.test_group_v1 import headers, push
from app.tests.test_room import session_record
from app.tests.test_sync import op_id, send
from app.tests.test_task_series import URL


def series(client, admin, count=6):
    key = op_id()
    start = date.today() + timedelta(days=60)
    days = [(start + timedelta(days=i)).isoformat() for i in range(count)]
    body = {
        "series_id": key,
        "confirmed": True,
        "rule": {"frequency": "daily", "start": days[0], "count": count},
        "dates": days,
        "task": {"title": "原排期"},
    }
    result = client.post(URL, headers=admin, json=body)
    assert result.is_success
    return key, result.json()["data"]["task_ids"]


def read(client, user):
    rows = client.get("/api/v1/sync/records", headers=user).json()["data"]["records"]
    return {r["id"]: r for r in rows if r["record"] and r["record"].get("recurringSeries")}


def write(client, user, row, **fields):
    return send(
        client,
        user,
        op_id(),
        [
            {
                "id": row["id"],
                "expectedRevision": row["revision"],
                "record": {**row["record"], **fields},
            }
        ],
    )


def test_edit_scoped_future_and_all(client):
    admin = headers(client)
    key, ids = series(client, admin)
    other = register_friend(client, admin, "scope@test.invalid", "另一学员")
    orig = read(client, admin)
    assert write(client, admin, orig[ids[1]], done=1, doneAt=1700000000000).is_success
    assert write(client, admin, orig[ids[2]], title="单次例外").is_success
    push(client, admin, [dict(session_record("effort", 90), taskId=ids[3])])
    before = read(client, admin)
    endpoint = f"{URL}/{key}/edit"
    draft = {
        "scope": "following",
        "anchor": ids[1],
        "anchor_revision": 2,
        "task": {"title": "未来"},
        "rule": {"frequency": "monthly", "start": (date.today() + timedelta(days=90)).isoformat()},
    }

    def preview(who=admin, **kw):
        return client.post(endpoint + "/preview", headers=who, json=draft | kw)

    assert preview(other).status_code == 404
    assert preview(anchor_revision=1).status_code == 409
    result = preview()
    assert result.is_success
    plan = result.json()["data"]
    assert [r["id"] for r in plan["changes"]] == ids[4:]
    assert read(client, admin) == before
    payload = draft | {"confirmed": True, "snapshot": plan["snapshot"], "operation_id": op_id()}

    def confirm(**kw):
        return client.post(endpoint, headers=admin, json=payload | kw)

    assert confirm(confirmed=False).status_code == 400
    assert confirm(scope="all_unstarted").status_code == 409
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: confirm(), range(2)))
    assert results[0].is_success and results[0].json() == results[1].json()
    assert confirm(operation_id=op_id()).status_code == 409
    current = read(client, admin)
    for k in ids[:4]:
        assert current[k] == before[k]
    for k in ids[4:]:
        new = current[k]["record"]
        assert new["title"] == "未来" and new["recurringSeries"]["version"] == 2
        assert (
            new["recurringSeries"]["occurrenceKey"]
            == orig[k]["record"]["recurringSeries"]["occurrenceKey"]
        )
        assert new["originalScheduledDay"] == orig[k]["record"]["scheduledDay"]
        assert not new["recurringSeries"]["exception"]
    assert write(client, admin, orig[ids[4]], title="离线旧版").status_code == 409
    assert (
        write(client, admin, {**orig[ids[4]], "revision": 2}, title="覆盖新版").status_code == 409
    )
    draft.update(scope="all_unstarted", task={"title": "全部未开始"}, rule=None)
    second = preview().json()["data"]
    assert [r["id"] for r in second["changes"]] == [ids[0], *ids[4:]]
    payload = draft | {"confirmed": True, "snapshot": second["snapshot"], "operation_id": op_id()}
    assert confirm().is_success
    final = read(client, admin)
    assert final[ids[0]]["record"]["recurringSeries"]["version"] == 3
    for k in ids[1:4]:
        assert final[k] == before[k]
    assert not read(client, other)


def test_range_rechecks_new_facts_and_lease(client):
    from app.models import TimerLease
    from app.time import utcnow

    admin = headers(client)
    key, ids = series(client, admin, 3)
    endpoint = f"{URL}/{key}/edit"
    draft = {
        "scope": "all_unstarted",
        "anchor": ids[0],
        "anchor_revision": 1,
        "task": {"title": "新排期"},
    }
    res = client.post(endpoint + "/preview", headers=admin, json=draft)
    assert res.is_success
    payload = draft | {
        "snapshot": res.json()["data"]["snapshot"],
        "confirmed": True,
        "operation_id": op_id(),
    }

    def confirm():
        return client.post(endpoint, headers=admin, json=payload)

    with client.app.state.session_factory.begin() as db:
        db.add(
            TimerLease(
                user_id=1,
                session_id="active",
                device_id="one",
                started_at=1800000000000,
                expires_at=utcnow() + timedelta(seconds=80),
            )
        )
    assert confirm().status_code == 409
    with client.app.state.session_factory.begin() as db:
        db.delete(db.get(TimerLease, 1))
    push(client, admin, [dict(session_record("late", 45), taskId=ids[-1])])
    assert confirm().status_code == 409
    assert all(r["revision"] == 1 for r in read(client, admin).values())


def test_template_version_pins_old_plan(client, monkeypatch):
    from app.modules.study.routes import schedule

    admin = headers(client)
    path = "/api/v1/v3/schedule-templates"
    url = path + "/foundation/apply"
    v1 = client.get(path, headers=admin).json()["data"][0]
    assert v1["version"] == 1
    first = client.post(url, headers=admin, json={"version": 1}).json()["data"]
    assert first["created"] == 5
    assert client.post(url, headers=admin, json={}).is_success
    tpl = schedule.SCHEDULE_TEMPLATES[0]
    monkeypatch.setitem(tpl, "version", 2)
    monkeypatch.setitem(tpl["items"][0], "title", "第二版起点")
    assert client.post(url, headers=admin, json={"version": 1}).status_code == 409
    assert client.post(url, headers=admin).status_code == 409
    second = client.post(url, headers=admin, json={"version": 2}).json()["data"]
    assert second["created"] == 5 and second["version"] == 2
    assert client.post(url, headers=admin, json={"version": 2}).json()["data"]["created"] == 0
    nodes = client.get("/api/v1/sync/records", headers=admin).json()["data"]["records"]
    rows = {r["id"]: r["record"] for r in nodes}
    for batch, version, title in [(first, 1, v1["items"][0]["title"]), (second, 2, "第二版起点")]:
        row = rows[batch["nodes"][0]["id"]]
        assert row["value"]["node_name"] == title
        assert row["templateSource"]["version"] == version
        assert row["templateSource"]["key"] == "foundation"
    assert (
        write(
            client,
            admin,
            {"id": row["id"], "record": row, "revision": 1},
            templateSource={"version": 5},
        ).status_code
        == 409
    )


def test_template_preview_binds_owner_date_and_content(client, monkeypatch):
    from app.models import User
    from app.modules.study.routes import schedule

    admin = headers(client)
    other = register_friend(client, admin, "preview@test.invalid", "另一学员")
    path = "/api/v1/v3/schedule-templates"
    apply = path + "/foundation/apply"
    factory = client.app.state.session_factory
    with factory.begin() as db:
        db.query(User).update({"exam_date": "2028-12-23"})

    def preview():
        res = client.get(path, headers=admin)
        assert res.headers.get("cache-control") == "no-store"
        return res.json()["data"][0]["preview"]

    first = preview()
    assert first["exam_date"] == "2028-12-23"
    assert first["dates"][0] == "2027-12-24"
    choice = {"version": 1, "snapshot": first["snapshot"]}
    assert client.post(apply, headers=other, json=choice).status_code == 409
    with factory.begin() as db:
        db.get(User, 1).exam_date = "2029-12-22"
    assert client.post(apply, headers=admin, json=choice).status_code == 409
    second = preview()
    assert second["exam_date"] == "2029-12-22"
    item = schedule.SCHEDULE_TEMPLATES[0]["items"][0]
    monkeypatch.setitem(item, "title", "更新后的节点")
    choice["snapshot"] = second["snapshot"]
    assert client.post(apply, headers=admin, json=choice).status_code == 409
    for actor in (admin, other):
        rows = client.get("/api/v1/sync/records", headers=actor).json()["data"]["records"]
        assert not any(row["id"].startswith("tpl-") for row in rows)
    final = preview()
    choice["snapshot"] = final["snapshot"]
    saved = client.post(apply, headers=admin, json=choice).json()["data"]
    assert [node["target_date"] for node in saved["nodes"]] == final["dates"]
    assert saved["nodes"][0]["title"] == "更新后的节点"
    assert client.post(apply, headers=admin, json=choice).json()["data"]["created"] == 0
    for day in ("0001-01-01", ""):
        with factory.begin() as db:
            db.get(User, 1).exam_date = day
        assert preview() is None
        assert client.post(apply, headers=admin, json=choice).status_code == 409
        assert client.post(apply, headers=admin, json={}).status_code == 422


def test_template_replay_returns_counts_not_deleted_data(client):
    from app.models import LearningOperation, LearningRecord, User

    admin = headers(client)
    other = register_friend(client, admin, "retry@test.invalid", "同伴")
    factory = client.app.state.session_factory
    with factory.begin() as db:
        db.query(User).update({"exam_date": "2028-12-23"})
    path = "/api/v1/v3/schedule-templates"
    url = path + "/foundation/apply"
    template = client.get(path, headers=admin).json()["data"][0]
    snapshot = template["preview"]["snapshot"]
    body = {"version": 1, "operation_id": op_id(), "snapshot": snapshot}

    def apply(_):
        return client.post(url, headers=admin, json=body)

    denied = send(
        client,
        admin,
        "template:" + body["operation_id"],
        [
            {
                "id": "stale",
                "expectedRevision": 0,
                "record": {"id": "stale", "type": "task", "title": "旧操作"},
            }
        ],
    )
    assert denied.status_code == 400 and denied.json()["code"] == 40004
    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(apply, range(2)))
    assert all(r.is_success for r in replies)
    original, replay = sorted([r.json()["data"] for r in replies], key=lambda x: x["replayed"])
    assert original["created"] == replay["created"] == 5
    assert not original["replayed"] and replay["replayed"]
    assert replay["nodes"] == [] and "exam_date" not in replay
    assert client.post(url, headers=other, json=body).status_code == 409
    assert client.post(url, headers=admin, json=body | {"snapshot": "a" * 64}).status_code == 409
    assert client.post(url, headers=admin, json={"operation_id": op_id()}).status_code == 400
    with factory.begin() as db:
        row = db.get(LearningRecord, (1, original["nodes"][0]["id"]))
        row.deleted = 1
        row.body = "null"
        db.get(User, 1).exam_date = "2029-12-22"
        receipt = db.get(LearningOperation, (1, "template:" + body["operation_id"]))
        assert (
            "2028-12-23" not in receipt.result
            and original["nodes"][0]["title"] not in receipt.result
        )
    assert apply(None).json()["data"] == replay
    assert client.post(url, headers=admin, json=body | {"operation_id": op_id()}).status_code == 409
    with factory() as db:
        assert db.get(LearningRecord, (1, original["nodes"][0]["id"])).deleted


def test_template_preview_reports_current_saved_nodes_across_devices(client):
    from app.models import LearningRecord, User
    from app.tests.conftest import login

    admin = headers(client)
    other = register_friend(client, admin, "nodes@test.invalid", "另一账号")
    factory = client.app.state.session_factory
    with factory.begin() as db:
        db.query(User).update({"exam_date": "2028-12-23"})
    path = "/api/v1/v3/schedule-templates"

    def preview(actor):
        return client.get(path, headers=actor).json()["data"][0]["preview"]

    first = preview(admin)
    assert first["states"] == ["new"] * 5
    choice = {"version": 1, "snapshot": first["snapshot"], "operation_id": op_id()}
    url = path + "/foundation/apply"
    client.post(url, headers=admin, json=choice).raise_for_status()
    # 首端没有收到保存结果。另一会话没有操作号，直接查看服务端的现状。
    fresh = login(client, "admin@test.com", "Admin2028")
    device = {"Authorization": "Bearer " + fresh["access_token"]}
    assert preview(device)["states"] == ["saved"] * 5
    assert preview(other)["states"] == ["new"] * 5
    with factory.begin() as db:
        row = db.get(LearningRecord, (1, "tpl-foundation-0"))
        row.deleted, row.body = 1, "null"
        row = db.get(LearningRecord, (1, "tpl-foundation-1"))
        row.body = '{"type":"timeNode","value":{"node_name":"私人改名"}}'
    current = preview(device)
    assert current["states"] == ["deleted", "different", "saved", "saved", "saved"]
    assert current["snapshot"] == first["snapshot"] and "私人改名" not in str(current)
    assert client.post(url, headers=device, json=choice).json()["data"]["replayed"]
    assert preview(device) == current
    with factory.begin() as db:
        db.get(User, 1).exam_date = "2029-12-22"
    assert preview(device)["states"] == ["deleted"] + ["different"] * 4
