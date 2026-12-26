import uuid

from app.tests.test_sync import headers, send, task


def test_incremental_cursor_includes_update_and_delete_and_idempotent_replay(client):
    h = headers(client)
    baseline = client.get("/api/v1/sync/records", headers=h).json()["data"]
    assert baseline["cursor"] == 0
    changes = [{"id": "cursor-task", "expectedRevision": 0, "record": task("cursor-task")}]
    operation = uuid.uuid4().hex
    assert send(client, h, operation, changes).status_code == 200
    first = client.get("/api/v1/sync/records?since=0", headers=h).json()["data"]
    assert first["cursor"] > 0 and len(first["records"]) == 1
    send(client, h, operation, changes)
    replay = client.get(f"/api/v1/sync/records?since={first['cursor']}", headers=h).json()["data"]
    assert replay["records"] == [] and replay["cursor"] == first["cursor"]
    send(
        client, h, uuid.uuid4().hex, [{"id": "cursor-task", "expectedRevision": 1, "record": None}]
    )
    deleted = client.get(f"/api/v1/sync/records?since={first['cursor']}", headers=h).json()["data"]
    assert deleted["records"] == [{"id": "cursor-task", "record": None, "revision": 2}]
    assert deleted["serverTime"] > 1700000000000


def test_cursor_ahead_of_restored_server_returns_full_snapshot(client):
    h = headers(client)
    send(
        client,
        h,
        uuid.uuid4().hex,
        [{"id": "restored", "expectedRevision": 0, "record": task("restored")}],
    )
    result = client.get("/api/v1/sync/records?since=999999", headers=h).json()["data"]
    assert result["records"][0]["id"] == "restored"
    assert client.get("/api/v1/sync/records?since=-1", headers=h).status_code == 400


def test_session_snapshot_pages_and_conflicts_do_not_query_per_session(client):
    import json

    from sqlalchemy import event

    from app.models import LearningRecord, User
    from app.modules.study.routes.timer import conflicts
    from app.modules.sync.services.sync import pull_records
    from app.tests.test_attachment import register_friend
    from app.tests.test_integrity_workflows import offline_overlap_records, record

    h = headers(client)
    sessions = offline_overlap_records()
    peer = register_friend(client, h, "peer@test.invalid", "另一个账号")
    shared_id = sessions[0]["id"]
    assert (
        send(
            client,
            peer,
            uuid.uuid4().hex,
            [{"id": shared_id, "expectedRevision": 0, "record": sessions[0]}],
        ).status_code
        == 200
    )
    start = sessions[0]["startedAt"]
    # Build a page boundary and keep a real overlap group on the first page.
    for i in range(197):
        end = start - i * 120_000
        sessions.append(dict(record(f"old-{i}"), startedAt=end - 60_000, endedAt=end))
    changes = [{"id": r["id"], "expectedRevision": 0, "record": r} for r in sessions]
    for page in (changes[:200], changes[200:]):
        assert send(client, h, uuid.uuid4().hex, page).status_code == 200
    with client.app.state.session_factory() as db:
        db.add(
            LearningRecord(
                user_id=1, id="legacy", body=json.dumps({"type": "session", "id": "legacy"})
            )
        )
        db.commit()

    def read(action):
        with client.app.state.session_factory() as db:
            user = db.get(User, 1)
            statements = []

            def count(*_):
                statements.append(1)

            conn = db.connection()
            event.listen(conn, "before_cursor_execute", count)
            try:
                data = action(db, user)
            finally:
                event.remove(conn, "before_cursor_execute", count)
            return data, len(statements)

    snapshot, full_count = read(lambda db, user: pull_records(db, user.id))
    first, page_count = read(lambda db, user: pull_records(db, user.id, 0))
    second, _ = read(lambda db, user: pull_records(db, user.id, first["cursor"]))
    issues, issue_count = read(lambda db, user: conflicts(user, db)["data"])
    assert (len(first["records"]), first["hasMore"]) == (200, True)
    assert (len(second["records"]), second["hasMore"]) == (2, False)
    assert second["cursor"] == snapshot["cursor"]
    by_id = {r["id"]: r for r in snapshot["records"]}
    assert len(by_id) == 203
    assert by_id.pop("legacy")["record"]["validation_issue"]
    assert {r["id"]: r for r in first["records"] + second["records"]} == by_id
    assert [i["id"] for i in issues["invalid"]] == ["legacy"]
    (group,) = issues["groups"]
    assert len(group["items"]) == 5
    for item in group["items"]:
        mirrored = by_id[item["id"]]
        assert mirrored["revision"] == item["revision"]
        assert mirrored["record"]["conflict_flag"] and mirrored["record"]["actualSec"] == 0
    assert by_id["old-196"]["record"]["actualSec"] == 60
    peer_rows = client.get("/api/v1/sync/records", headers=peer).json()["data"]["records"]
    assert [r["id"] for r in peer_rows] == [shared_id]
    assert peer_rows[0]["record"]["actualSec"] == 1500
    assert not client.get("/api/v1/timer/conflicts", headers=peer).json()["data"]["groups"]
    assert full_count <= 3 and page_count <= 4 and issue_count <= 3, (
        full_count,
        page_count,
        issue_count,
    )
