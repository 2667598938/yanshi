"""#199 historical snapshot. Run only in a temporary server export of #236."""

import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.main import create_app
from app.models import Room, RoomMember, User
from app.services import room_transfer
from app.services.security import hash_password
from app.tests.conftest import login
from app.time import utcnow

ROOM = "/api/v1/rooms/7"
PASSWORD = "Fixture2026!"


@pytest.fixture
def migrated(tmp_path, monkeypatch):
    path = tmp_path / "legacy.sqlite"
    url = "sqlite:///" + path.as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("ENVIRONMENT", "test")
    if path.exists() or Settings().database_url != url:
        pytest.fail("expected a fresh temporary SQLite database")
    root = Path(__file__).resolve().parents[2]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(config, "c2e4f6a8b0d2")
    with closing(sqlite3.connect(path)) as db, db:
        for uid in (41, 42):
            db.execute(
                "INSERT INTO users(id,email,nickname,password_hash,role,status,created_at) "
                "VALUES (?,?,?,?,'member','active',CURRENT_TIMESTAMP)",
                (uid, f"room{uid}@test.com", str(uid), hash_password(PASSWORD)),
            )
        db.execute(
            "INSERT INTO rooms(id,code,name,owner_id,visibility,created_at) "
            "VALUES (7,'OLD007','legacy',41,'private',CURRENT_TIMESTAMP)"
        )
        db.execute(
            "INSERT INTO room_members(room_id,user_id,role,joined_at) "
            "VALUES (7,41,'owner',CURRENT_TIMESTAMP)"
        )
    command.upgrade(config, "head")
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT sharing_confirmed FROM room_members").fetchall() == [(0,)]
    settings = Settings(
        _env_file=None, database_url=url, environment="test",
        auth_email_domains="", mail_console=True, volc_api_key="",
    )
    app = create_app(settings)
    client = TestClient(app)
    try:
        yield client
    finally:
        client.close()
        app.state.engine.dispose()


@pytest.mark.parametrize("confirm", ["never", "before_proposal", "while_pending"])
def test_legacy_owner_readback(migrated, confirm):
    client = migrated
    sessions = client.app.state.session_factory

    def headers(uid):
        token = login(client, f"room{uid}@test.com", PASSWORD)["access_token"]
        return {"Authorization": "Bearer " + token}

    a, b = headers(41), headers(42)

    def read(actor, expected_roles):
        response = client.get(ROOM, headers=actor)
        assert response.status_code == 200
        data = response.json()["data"]
        assert {m["user_id"]: m["role"] for m in data["members"]} == expected_roles
        assert data["room"]["my_role"] == expected_roles[41 if actor == a else 42]
        return data["room"]

    def consent(status):
        response = client.post(ROOM + "/sharing/confirm", headers=a, json={"accept_sharing": True})
        assert response.status_code == status

    def invite(actor, owner):
        result = client.post(
            ROOM + "/join", headers=actor,
            json={"code": owner["code"], "accept_sharing": True},
        )
        assert result.status_code == 200

    original = read(a, {41: "owner"})
    assert original["sharing_confirmed"] is False and original["room_type"] == "text_room"
    assert original["visibility"] == "private" and original["capacity"] == 50
    applied = client.post(ROOM + "/apply", headers=b, json={"accept_sharing": True})
    assert applied.status_code == 410
    invite(b, original)
    if confirm == "before_proposal":
        consent(200)
    with sessions() as db:
        request = room_transfer.propose(
            db, db.get(User, 41), db.get(Room, 7), 42, deadline=utcnow() + timedelta(minutes=5)
        )
    for actor in (a, b):
        read(actor, {41: "owner", 42: "member"})
    if confirm == "while_pending":
        consent(200)
    with sessions() as db:
        room_transfer.accept(db, db.get(User, 42), db.get(Room, 7), request, revision=1)
    with sessions() as db:
        assert db.get(Room, 7).owner_id == 42
        members = db.scalars(select(RoomMember).where(RoomMember.room_id == 7)).all()
        assert {m.user_id: (m.role, m.sharing_confirmed) for m in members} == {
            41: ("member", confirm != "never"), 42: ("owner", True)
        }
    if confirm == "never":
        # This is the observed gap, not a requirement to keep returning 403.
        assert client.get(ROOM, headers=a).status_code == 403
        new_owner = read(b, {42: "owner"})
        consent(403)
        invite(a, new_owner)
    for actor in (a, b):
        read(actor, {41: "member", 42: "owner"})
