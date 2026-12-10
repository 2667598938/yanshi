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


def test_idempotent_replay_closes_write_transaction(client):
    """幂等命中直接返回时必须关闭 BEGIN IMMEDIATE 写事务，不留写锁。"""
    from sqlalchemy import select

    from app.models import User
    from app.services.sync import execute_commands

    headers(client)
    command = {
        "operationId": uuid.uuid4().hex,
        "changes": [{"id": "lock-task", "expectedRevision": 0, "record": task("lock-task")}],
    }
    with client.app.state.session_factory() as db:
        uid = db.scalar(select(User.id).where(User.email == "admin@test.com"))
        first = execute_commands(db, uid, command)
        replay = execute_commands(db, uid, command)
        assert replay == first
        assert not db.in_transaction()
