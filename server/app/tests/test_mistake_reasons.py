"""Custom mistake labels may not mask preset reasons or cross user boundaries."""


def test_error_type_preset_collisions_and_foreign_edits(client):
    from app.tests.test_room_sharing import account, admin

    owner = admin(client)
    _, one = account(client, owner, 1)
    _, two = account(client, owner, 2)
    base = "/api/v1/mistake/error-types"
    for name in [" 计算失误 ", "concept"]:
        assert client.post(base, headers=one, json={"name": name}).status_code == 409
    name = {"name": "量纲分析"}
    first = client.post(base, headers=one, json=name).json()["data"]
    url = f"{base}/{first['id']}"
    assert client.post(base, headers=two, json=name).status_code == 200
    assert client.put(url, headers=two, json={"name": "外部修改"}).status_code == 404
    assert client.delete(url, headers=two).status_code == 404
    assert client.put(url, headers=one, json={"name": "calc"}).status_code == 409
    assert client.get(base, headers=one).json()["data"]["custom"] == [first]


def test_concurrent_creations_share_the_last_slot(client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from app.models import UserErrorType
    from app.tests.test_room_sharing import account, admin

    uid, headers = account(client, admin(client), 1)
    base = "/api/v1/mistake/error-types"
    with client.app.state.session_factory() as db:
        db.add_all(UserErrorType(user_id=uid, name=f"已有{i}") for i in range(29))
        db.commit()
    start = Barrier(2)

    def add(name):
        start.wait(timeout=10)
        return client.post(base, headers=headers, json={"name": name})

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(add, ["末项甲", "末项乙"]))
    assert sorted(response.status_code for response in results) == [200, 400]
    items = client.get(base, headers=headers).json()["data"]["custom"]
    assert len(items) == 30
    assert items[-1] == next(r.json()["data"] for r in results if r.is_success)


def test_old_version_cannot_rename_or_remove_new_label(client):
    from app.tests.test_room_sharing import account, admin

    owner = admin(client)
    _, one = account(client, owner, 1)
    _, two = account(client, owner, 2)
    base = "/api/v1/mistake/error-types"
    original = client.post(base, headers=one, json={"name": "忘记进位"}).json()["data"]
    assert client.get(base, headers=one).json()["data"]["custom"] == [original]
    url = f"{base}/{original['id']}"
    stale = {"expected_version": original["version"]}
    updated = client.put(url, headers=one, params=stale, json={"name": "遗漏进位"})
    assert updated.is_success
    latest = updated.json()["data"]
    assert latest["version"] != original["version"]
    assert client.delete(url, headers=two, params=stale).status_code == 404
    assert client.delete(url, headers=one, params=stale).status_code == 409
    assert client.put(url, headers=one, params=stale, json={"name": "旧稿"}).status_code == 409
    assert client.get(base, headers=one).json()["data"]["custom"] == [latest]
    assert client.delete(
        url, headers=one, params={"expected_version": latest["version"]}
    ).is_success


def test_concurrent_renames_only_update_the_displayed_version(client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from app.tests.test_room_sharing import account, admin

    _, headers = account(client, admin(client), 1)
    base = "/api/v1/mistake/error-types"
    original = client.post(base, headers=headers, json={"name": "原名称"}).json()["data"]
    start = Barrier(2)

    def rename(name):
        start.wait(timeout=10)
        return client.put(
            f"{base}/{original['id']}",
            headers=headers,
            params={"expected_version": original["version"]},
            json={"name": name},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(rename, ["新名甲", "新名乙"]))
    assert sorted(response.status_code for response in results) == [200, 409]
    items = client.get(base, headers=headers).json()["data"]["custom"]
    assert items == [next(r.json()["data"] for r in results if r.is_success)]


def test_restored_name_rejects_both_stale_actions(client):
    from app.tests.test_room_sharing import account, admin

    _, headers = account(client, admin(client), 1)
    base = "/api/v1/mistake/error-types"

    def create():
        return client.post(base, headers=headers, json={"name": "换算"}).json()["data"]

    for action in ("rename", "delete"):
        original = create()
        url = f"{base}/{original['id']}"
        stale = {"expected_version": original["version"]}
        # Legacy clients omit the version. Their edits must still advance it.
        other = client.put(url, headers=headers, json={"name": "量纲"}).json()["data"]
        restored = client.put(url, headers=headers, json={"name": "换算"}).json()["data"]
        if action == "rename":
            result = client.put(url, headers=headers, params=stale, json={"name": "过期编辑"})
        else:
            result = client.delete(url, headers=headers, params=stale)
        assert result.status_code == 409
        assert len({r["version"] for r in (original, other, restored)}) == 3
        assert client.get(base, headers=headers).json()["data"]["custom"] == [restored]
        current = {"expected_version": restored["version"]}
        noop = client.put(url, headers=headers, params=current, json={"name": " 换算 "})
        assert noop.json()["data"] == restored
        assert client.delete(url, headers=headers, params=current).is_success


def verify_reason_migration(config, engine):
    import pytest
    from sqlalchemy import inspect, text

    from alembic import command

    previous = "c2a5417fe9d6"
    target = "af72d391c8b4"
    command.upgrade(config, previous)
    with engine.begin() as db:
        db.execute(
            text("""INSERT INTO users (id,email,password_hash,nickname,role,status,created_at)
         VALUES (404040,'reason-migration@test.invalid','unused','Fixture','member','active',CURRENT_TIMESTAMP)""")
        )
        db.execute(
            text("""INSERT INTO user_error_types (id,user_id,name,created_at)
         VALUES (101,404040,'检查单位',CURRENT_TIMESTAMP)""")
        )
    row = text("SELECT id,user_id,name,created_at FROM user_error_types WHERE id=101")
    with engine.connect() as db:
        before = db.execute(row).one()
    command.upgrade(config, target)
    command.downgrade(config, previous)
    assert "revision" not in {v["name"] for v in inspect(engine).get_columns("user_error_types")}
    command.upgrade(config, target)
    with engine.begin() as db:
        assert db.execute(row).one() == before
        assert db.scalar(text("SELECT revision FROM user_error_types WHERE id=101")) == 1
        db.execute(text("UPDATE user_error_types SET revision=3 WHERE id=101"))
    with pytest.raises(RuntimeError, match="retain schema"):
        command.downgrade(config, previous)
    with engine.connect() as db:
        assert db.scalar(text("SELECT revision FROM user_error_types WHERE id=101")) == 3
        assert db.execute(row).one() == before
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == target


def test_sqlite_reason_migration(tmp_path, monkeypatch):
    from pathlib import Path

    from alembic.config import Config
    from sqlalchemy import create_engine

    root = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "reasons.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    engine = create_engine(url)
    try:
        verify_reason_migration(config, engine)
    finally:
        engine.dispose()


def test_failed_rename_keeps_revision_and_pre_upgrade_token_is_stale(client):
    import hashlib

    from app.models import UserErrorType
    from app.tests.test_room_sharing import account, admin

    _, headers = account(client, admin(client), 1)
    base = "/api/v1/mistake/error-types"
    original, _ = [
        client.post(base, headers=headers, json={"name": name}).json()["data"]
        for name in ("角度", "弧度")
    ]
    url = f"{base}/{original['id']}"
    with client.app.state.session_factory() as db:
        row = db.get(UserErrorType, original["id"])
        old_state = f"{row.id}:{row.created_at.isoformat()}:{row.name}"
        assert row.revision == 1
    old = {"expected_version": hashlib.sha256(old_state.encode()).hexdigest()}
    assert client.delete(url, headers=headers, params=old).status_code == 409
    current = {"expected_version": original["version"]}
    colliding = client.put(url, headers=headers, params=current, json={"name": "弧度"})
    assert colliding.status_code == 409
    assert client.get(base, headers=headers).json()["data"]["custom"][0] == original
    assert client.put(url, headers=headers, params=current, json={"name": "角度制"}).is_success
    with client.app.state.session_factory() as db:
        assert db.get(UserErrorType, original["id"]).revision == 2
    assert client.delete(url, headers=headers).is_success
