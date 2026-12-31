"""A second login must not collect an upload before the offline command commits."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select

from app.main import create_app
from app.models import Attachment, Audit
from app.services import attachments
from app.tests.conftest import login
from app.tests.test_attachment import retry_upload, upload
from app.tests.test_attachment_retention import ROOT, retention_store, view
from app.tests.test_operations import h
from app.tests.test_room_sharing import account, admin
from app.time import utcnow

COMMANDS = "/api/v1/sync/commands"


def pending_pair(client, owner):
    images = [
        retry_upload(client, owner, f"{field}:0:offline").json()["data"]
        for field in ("images", "answerImages")
    ]
    keys = [image["key"] for image in images]
    record = {"id": "offline", "type": "mistake", "images": keys[:1], "answerImages": keys[1:]}
    command = {
        "operationId": "offline-add",
        "changes": [{"id": "offline", "record": record, "expectedRevision": 0}],
    }
    return keys, command, sum(image["size"] for image in images)


def age_uploads(client, uid):
    with client.app.state.session_factory.begin() as db:
        for row in db.scalars(select(Attachment).where(Attachment.uploader_id == uid)):
            row.created_at = utcnow() - timedelta(days=120)


def second_login(client):
    return h(login(client, "circle-1@test.com", "Circle2026!")["access_token"])


@pytest.mark.parametrize("action", ["delete", "reclaim"])
def test_ticket_can_commit_while_cleanup_waits_for_its_image(client, monkeypatch, action):
    engine = client.app.state.engine
    if engine.dialect.name != "postgresql":
        pytest.skip("Requires PostgreSQL row and foreign key locks")
    uid, owner = account(client, admin(client), 1)
    key = upload(client, ROOT + "/image", owner, biz="proof").json()["data"]["key"]
    age_uploads(client, uid)
    locked, cleanup_ready = Event(), Event()
    lock = attachments.lock_attachments

    def hold_ticket_image(db, **kwargs):
        rows = lock(db, **kwargs)
        if kwargs.get("owner_id") == uid:
            locked.set()
            assert cleanup_ready.wait(10)
        return rows

    def before_sql(conn, cursor, statement, parameters, context, executemany):
        if locked.is_set() and "FROM attachments" in statement and "FOR UPDATE" in statement:
            cleanup_ready.set()

    monkeypatch.setattr(attachments, "lock_attachments", hold_ticket_image)
    event.listen(engine, "before_cursor_execute", before_sql)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            ticket = pool.submit(
                client.post,
                "/api/v1/support/tickets",
                headers=owner,
                json={
                    "category": "learning",
                    "subject": "图片保留",
                    "description": "工单提交时另一设备正在清理图片",
                    "attachment_keys": [key],
                },
            )
            assert locked.wait(10)
            if action == "delete":
                cleanup = pool.submit(client.delete, ROOT, params={"key": key}, headers=owner)
            else:
                cleanup = pool.submit(client.post, ROOT + "/reclaim", headers=owner)
            assert ticket.result(timeout=20).status_code == 200
            result = cleanup.result(timeout=20)
            if action == "delete":
                assert result.status_code == 409
            else:
                assert result.json()["data"]["deleted"] == 0
    finally:
        event.remove(engine, "before_cursor_execute", before_sql)
    assert view(client, owner, key).is_success


@pytest.mark.parametrize("selected", [True, False])
def test_reclaim_while_offline_then_restart(client, selected, retention_store):
    owner = admin(client)
    uid, a = account(client, owner, 1)
    _, other = account(client, owner, 2)
    b = second_login(client)
    assert a != b
    keys, command, size = pending_pair(client, a)
    original = {key: (retention_store / key).read_bytes() for key in keys}
    free = upload(client, ROOT + "/image", b, biz="mistake").json()["data"]
    age_uploads(client, uid)

    # Neither a failed revision check nor a foreign user's submission binds the pair.
    wrong = {**command, "changes": [{**command["changes"][0], "expectedRevision": 7}]}
    assert client.post(COMMANDS, headers=a, json=wrong).status_code == 409
    assert client.post(COMMANDS, headers=other, json=command).status_code == 400
    state = client.app.state
    preview = client.get(ROOT + "/storage?include_candidates=true", headers=b).json()["data"]
    assert {item["key"] for item in preview["candidates"]} == {free["key"]}
    if selected:
        # Also simulate a stale confirmation containing the pending objects.
        result = client.post(ROOT + "/reclaim-selected", headers=b, json=[*keys, free["key"]])
    else:
        result = client.post(ROOT + "/reclaim", headers=b)
    data = result.json()["data"]
    assert (data["deleted"], data["freed_bytes"], data["failed"]) == (1, free["size"], 0)
    assert not (retention_store / free["key"]).exists()
    with state.session_factory() as db:
        assert attachments.used_bytes(db, uid) == size
        assert (
            db.scalar(
                select(Audit.detail).where(Audit.action == "image.reclaim", Audit.user_id == uid)
            )
            == "marked 1 items"
        )

    # Fresh server, session pool and login, replaying only JSON (no local image bytes).
    restarted = create_app(state.settings)
    cold = TestClient(restarted)
    try:
        fresh = second_login(cold)
        response = cold.post(COMMANDS, headers=fresh, json=command)
        assert (
            response.is_success
            and response.json()["data"]["changed"][0]["record"] == command["changes"][0]["record"]
        )
        assert cold.post(COMMANDS, headers=fresh, json=command).json() == response.json()
        assert cold.post(ROOT + "/reclaim", headers=b).json()["data"]["deleted"] == 0
        for key in keys:
            assert view(cold, fresh, key).content == original[key]
            assert view(cold, other, key).status_code == 404
        with restarted.state.session_factory() as db:
            assert attachments.used_bytes(db, uid) == size
        # Once a committed edit actually removes the links they become ordinary orphans.
        remove = {
            "operationId": "remove",
            "changes": [{"id": "offline", "expectedRevision": 1, "record": None}],
        }
        assert cold.post(COMMANDS, headers=fresh, json=remove).is_success
        result = cold.post(ROOT + "/reclaim", headers=b).json()["data"]
        assert result["deleted"] == 2 and result["freed_bytes"] == size
        assert cold.get(ROOT + "/storage", headers=b).json()["data"]["used_bytes"] == 0
    finally:
        cold.close()
        restarted.state.engine.dispose()


def test_confirm_races_first_binding(client):
    uid, a = account(client, admin(client), 1)
    b = second_login(client)
    keys, command, size = pending_pair(client, a)
    age_uploads(client, uid)
    start = Barrier(2)

    def send(url, auth, body):
        start.wait(timeout=10)
        return client.post(url, headers=auth, json=body)

    with ThreadPoolExecutor(max_workers=2) as pool:
        submit = pool.submit(send, COMMANDS, a, command)
        reclaim = pool.submit(send, ROOT + "/reclaim-selected", b, keys[::-1])
        assert submit.result(timeout=20).is_success
        assert reclaim.result(timeout=20).json()["data"]["deleted"] == 0
    assert all(view(client, b, key).is_success for key in keys)
    with client.app.state.session_factory() as db:
        assert attachments.used_bytes(db, uid) == size


def test_reusing_detached_slot_reinstates_protection(client):
    uid, a = account(client, admin(client), 1)
    b = second_login(client)
    keys, command, _ = pending_pair(client, a)
    assert client.post(COMMANDS, headers=a, json=command).is_success
    remove = {
        "operationId": "detach",
        "changes": [{"id": "offline", "expectedRevision": 1, "record": None}],
    }
    assert client.post(COMMANDS, headers=a, json=remove).is_success
    age_uploads(client, uid)
    assert retry_upload(client, a, "images:0:offline").json()["data"]["key"] == keys[0]
    assert client.post(ROOT + "/reclaim", headers=b).json()["data"]["deleted"] == 1
    assert view(client, a, keys[0]).is_success
    assert view(client, a, keys[1]).status_code == 404


def verify_pending_migration(config, engine):
    import json

    from sqlalchemy import text

    from alembic import command

    previous = "af72d391c8b4"
    target = "4ec0fdf293ac"
    command.upgrade(config, previous)
    with engine.begin() as db:
        db.execute(
            text("""INSERT INTO users (id,email,password_hash,nickname,role,status,created_at)
            VALUES (404041,'pending@test.invalid','unused','Fixture','member','active',CURRENT_TIMESTAMP)""")
        )
        db.execute(
            text("""INSERT INTO attachments
            (uploader_id,object_key,biz_type,mistake_fingerprint,created_at)
            VALUES (404041,:key,'mistake',:fingerprint,CURRENT_TIMESTAMP)"""),
            [
                {"key": name, "fingerprint": fingerprint}
                for name, fingerprint in [
                    ("question", "a" * 64),
                    ("answer", "b" * 64),
                    ("pending", "c" * 64),
                    ("legacy", None),
                ]
            ],
        )
        db.execute(
            text("""INSERT INTO learning_records (user_id,id,body,updated_at)
            VALUES (404041,'bound',:body,CURRENT_TIMESTAMP)"""),
            {
                "body": json.dumps(
                    {"type": "mistake", "images": ["question"], "answerImages": ["answer"]}
                )
            },
        )
    command.upgrade(config, target)
    with engine.connect() as db:
        assert db.scalars(
            text("SELECT object_key FROM attachments WHERE mistake_pending")
        ).all() == ["pending"]
    with pytest.raises(RuntimeError, match="pending mistake uploads"):
        command.downgrade(config, previous)
    with engine.begin() as db:
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == target
        db.execute(text("UPDATE attachments SET mistake_pending=false WHERE object_key='pending'"))
    command.downgrade(config, previous)
    command.upgrade(config, target)


def test_sqlite_pending_migration(tmp_path, monkeypatch):
    from pathlib import Path

    from alembic.config import Config
    from sqlalchemy import create_engine

    root = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "pending.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    engine = create_engine(url)
    try:
        verify_pending_migration(config, engine)
    finally:
        engine.dispose()
