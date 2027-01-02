"""The same object key in a different store is not a deletion target."""

import json
import zipfile
from datetime import timedelta
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, select, text

from alembic import command
from app.database import make_database
from app.models import Attachment
from app.services import attachments
from app.services.image_storage import LOCAL_ORIGIN, ImageStorage
from app.tests.test_attachment import retry_upload, upload
from app.tests.test_attachment_recovery import FakeBucket
from app.tests.test_room_sharing import admin
from app.time import utcnow

ROOT = "/api/v1/attachments"


def _row(db, key):
    return db.scalar(select(Attachment).filter_by(object_key=key))


@pytest.mark.parametrize("backend", ["local", "qiniu"])
def test_retry_checks_original_store_and_skips_unavailable_page(
    client, tmp_path, monkeypatch, backend
):
    state = client.app.state
    settings = state.settings
    headers = admin(client)
    store_a = settings.image_directory if backend == "local" else tmp_path / "bucket"
    store_b = tmp_path / "other"
    calls = []
    if backend == "qiniu":
        monkeypatch.setattr(settings, "image_storage", "qiniu")
        monkeypatch.setattr(settings, "qiniu_bucket", "synthetic")
        monkeypatch.setattr(settings, "qiniu_access_key", "fixture")

        def bucket(storage):
            calls.append(storage.s.qiniu_bucket)
            return FakeBucket(store_a)

        monkeypatch.setattr(ImageStorage, "_s3_client", bucket)

    saved = upload(client, ROOT + "/image", headers, biz="mistake").json()["data"]
    key = saved["key"]
    original = (store_a / key).read_bytes()
    with state.session_factory.begin() as db:
        row = _row(db, key)
        uid = row.uploader_id
        row.created_at = utcnow() - timedelta(hours=25)

    def unavailable(*args):
        raise OSError("fixture unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(ImageStorage, "delete", unavailable)
        response = client.post(ROOT + "/reclaim-selected", headers=headers, json=[key])
        assert response.json()["data"]["failed"] == 1

    calls.clear()
    replaced = settings.model_copy(
        update={"image_directory": store_b} if backend == "local" else {"qiniu_bucket": "other"}
    )
    for present in (False, True):
        if present:
            (store_b / key).parent.mkdir(parents=True)
            (store_b / key).write_bytes(b"unrelated")
        assert attachments.purge_deleted_attachments(state.session_factory, replaced) == 0
        assert not calls
        if present:
            assert (store_b / key).read_bytes() == b"unrelated"
        assert (store_a / key).read_bytes() == original
        with state.session_factory() as db:
            assert _row(db, key).deleted_at is not None
            assert attachments.used_bytes(db, uid) == len(original)

    # A retained old row at the front must not starve a later, verifiable one.
    with state.session_factory.begin() as db:
        row = _row(db, key)
        row.location_tag = None
    second = upload(client, ROOT + "/image", headers, biz="mistake").json()["data"]["key"]
    with state.session_factory.begin() as db:
        attachments.mark_deleted(_row(db, second))
    calls.clear()
    assert attachments.purge_deleted_attachments(state.session_factory, settings, limit=1) == 1
    assert not (store_a / second).exists()
    assert (store_a / key).read_bytes() == original
    assert attachments.purge_deleted_attachments(state.session_factory, settings) == 0
    with state.session_factory.begin() as db:
        assert attachments.used_bytes(db, uid) == len(original)
        _row(db, key).location_tag = attachments._location(settings, backend)
    calls.clear()
    assert attachments.purge_deleted_attachments(state.session_factory, settings) == 1
    assert attachments.purge_deleted_attachments(state.session_factory, settings) == 0
    assert calls == (["synthetic"] if backend == "qiniu" else [])
    assert not (store_a / key).exists()
    assert (store_b / key).read_bytes() == b"unrelated"
    with state.session_factory() as db:
        assert attachments.used_bytes(db, uid) == 0


def test_replacement_store_is_not_a_receipt_or_a_reclaim_candidate(client, tmp_path, monkeypatch):
    state = client.app.state
    headers = admin(client)
    saved = retry_upload(client, headers).json()["data"]
    key = saved["key"]
    with state.session_factory.begin() as db:
        row = _row(db, key)
        row.created_at = utcnow() - timedelta(hours=25)
        row.mistake_pending = False
    other = tmp_path / "replacement"
    (other / key).parent.mkdir(parents=True)
    (other / key).write_bytes(b"unrelated")

    def candidates():
        data = client.get(ROOT + "/storage?include_candidates=true", headers=headers).json()["data"]
        assert data["used_bytes"] == saved["size"]
        return data["candidates"]

    with monkeypatch.context() as patch:
        patch.setattr(state.settings, "image_directory", other)
        assert client.get(ROOT + "/view", headers=headers, params={"key": key}).status_code == 503
        assert retry_upload(client, headers).status_code == 503
        assert client.delete(ROOT, headers=headers, params={"key": key}).status_code == 503
        assert candidates() == []
        assert client.post(ROOT + "/reclaim", headers=headers).json()["data"]["deleted"] == 0
        assert (other / key).read_bytes() == b"unrelated"
    assert [item["key"] for item in candidates()] == [key]
    with state.session_factory.begin() as db:
        _row(db, key).location_tag = None
    assert client.get(ROOT + "/view", headers=headers, params={"key": key}).is_success
    assert client.delete(ROOT, headers=headers, params={"key": key}).status_code == 503
    assert candidates() == []


def test_location_migration_does_not_infer_history_or_discard_evidence(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[2]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    url = "sqlite:///" + str(tmp_path / "location.sqlite")
    monkeypatch.setenv("DATABASE_URL", url)
    engine = create_engine(url)
    target = "3be78b59d413"
    previous = "4ec0fdf293ac"
    command.upgrade(config, previous)
    with engine.begin() as db:
        db.execute(
            text("""INSERT INTO users (id,email,password_hash,nickname,role,status,created_at)
            VALUES (1,'local@test.invalid','unused','Fixture','member','active',CURRENT_TIMESTAMP)""")
        )
        db.execute(
            text("""INSERT INTO attachments (uploader_id,object_key,biz_type,created_at)
            VALUES (1,'historical','mistake',CURRENT_TIMESTAMP)""")
        )
    command.upgrade(config, target)
    with engine.begin() as db:
        assert db.execute(text("SELECT location_tag FROM attachments")).scalar_one() is None
    command.downgrade(config, previous)
    command.upgrade(config, target)
    with engine.begin() as db:
        db.execute(text("UPDATE attachments SET location_tag=:tag"), {"tag": "f" * 64})
    with pytest.raises(RuntimeError, match="attachment storage locations"):
        command.downgrade(config, previous)
    with engine.connect() as db:
        assert db.execute(text("SELECT location_tag FROM attachments")).scalar_one() == "f" * 64
    engine.dispose()


def test_backup_rejects_wrong_root_and_verified_restore_remains_readable(
    client, tmp_path, monkeypatch
):
    from app.services.backup import create_backup, verify_and_restore

    state = client.app.state
    headers = admin(client)
    if not state.settings.is_sqlite:
        pytest.skip("SQLite archive only")
    key = retry_upload(client, headers).json()["data"]["key"]
    settings = state.settings
    original = (settings.image_directory / key).read_bytes()
    wrong = tmp_path / "different"
    (wrong / key).parent.mkdir(parents=True)
    (wrong / key).write_bytes(b"x" * len(original))
    with pytest.raises(ValueError, match="存储位置"):
        create_backup(settings.model_copy(update={"image_directory": wrong}), tmp_path / "wrong")

    archive = create_backup(settings, tmp_path / "backups", verify_restore=True)
    assert not (settings.image_directory / LOCAL_ORIGIN).exists()
    # Losing the origin must fail even if an older exporter also dropped it
    # from the manifest. Never silently bind to the new target directory.
    incomplete = tmp_path / "missing-origin.zip"
    with zipfile.ZipFile(archive) as source, zipfile.ZipFile(incomplete, "w") as copy:
        manifest = json.loads(source.read("manifest.json"))
        del manifest["files"]["uploads/" + LOCAL_ORIGIN]
        for name in manifest["files"]:
            copy.writestr(name, source.read(name))
        copy.writestr("manifest.json", json.dumps(manifest))
    restored = tmp_path / "verified"
    with pytest.raises(ValueError, match="存储位置"):
        verify_and_restore(incomplete, restored)
    assert not restored.exists()
    verify_and_restore(archive, restored)
    url = "sqlite:///" + str(restored / "database.sqlite")
    copied = settings.model_copy(
        update={"image_directory": restored / "uploads", "database_url": url}
    )
    engine, sessions = make_database(url)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(state, "settings", copied)
            patch.setattr(state, "session_factory", sessions)
            view = client.get(ROOT + "/view", headers=headers, params={"key": key})
            assert view.is_success and view.content == original
            assert client.delete(ROOT, headers=headers, params={"key": key}).is_success
            assert not (copied.image_directory / key).exists()
        assert (settings.image_directory / key).read_bytes() == original
        assert (wrong / key).read_bytes() == b"x" * len(original)
    finally:
        engine.dispose()


@pytest.mark.parametrize("unfinished", [True, False])
def test_backup_with_only_pending_cleanup_retains_location(client, tmp_path, unfinished):
    from app.models import AttachmentWrite
    from app.services.backup import create_backup, verify_and_restore

    state = client.app.state
    if not state.settings.is_sqlite:
        pytest.skip("SQLite archive only")
    saved = retry_upload(client, admin(client)).json()["data"]
    key = saved["key"]
    with state.session_factory.begin() as db:
        row = _row(db, key)
        uid = row.uploader_id
        if unfinished:
            db.add(
                AttachmentWrite(
                    object_key=key,
                    storage_backend="local",
                    location_tag=row.location_tag,
                    retry_at=utcnow() - timedelta(hours=1),
                )
            )
            db.delete(row)
        else:
            attachments.mark_deleted(row)

    archive = create_backup(state.settings, tmp_path / "archive")
    restored = tmp_path / "restored"
    verify_and_restore(archive, restored)
    url = "sqlite:///" + str(restored / "database.sqlite")
    settings = state.settings.model_copy(
        update={"image_directory": restored / "uploads", "database_url": url}
    )
    engine, sessions = make_database(url)
    try:
        cleanup = (
            attachments.recover_interrupted_writes
            if unfinished
            else attachments.purge_deleted_attachments
        )
        assert cleanup(sessions, settings) == 1
        assert cleanup(sessions, settings) == 0
        with sessions() as db:
            assert db.get(AttachmentWrite, key) is None
            assert _row(db, key) is None
            assert attachments.used_bytes(db, uid) == 0
        assert not (settings.image_directory / key).exists()
        assert (state.settings.image_directory / key).stat().st_size == saved["size"]
    finally:
        engine.dispose()


def test_backup_legacy_write_without_marker_is_restorable_but_not_deletable(client, tmp_path):
    from app.errors import ApiError
    from app.models import AttachmentWrite, User
    from app.services.backup import create_backup, verify_and_restore

    state = client.app.state
    if not state.settings.is_sqlite:
        pytest.skip("SQLite archive only")
    saved = retry_upload(client, admin(client)).json()["data"]
    key = saved["key"]
    with state.session_factory.begin() as db:
        row = _row(db, key)
        db.add(
            AttachmentWrite(
                object_key=key,
                storage_backend="local",
                location_tag=row.location_tag,
                retry_at=utcnow() - timedelta(hours=1),
            )
        )
        db.delete(row)
        db.flush()
        db.execute(text("DROP INDEX ix_attachments_location"))
        db.execute(text("DROP INDEX ix_attachment_writes_location"))
        db.execute(text("ALTER TABLE attachments DROP COLUMN location_tag"))

    # The previous exporter always archived this schema without an origin marker.
    archive = create_backup(state.settings, tmp_path / "archive")
    with zipfile.ZipFile(archive) as source:
        assert "uploads/" + LOCAL_ORIGIN not in source.namelist()
    restored = tmp_path / "restored"
    verify_and_restore(archive, restored)
    url = "sqlite:///" + str(restored / "database.sqlite")
    settings = state.settings.model_copy(
        update={"image_directory": restored / "uploads", "database_url": url}
    )
    engine, sessions = make_database(url)
    try:
        assert not (settings.image_directory / LOCAL_ORIGIN).exists()
        with engine.begin() as db:
            db.execute(text("ALTER TABLE attachments ADD COLUMN location_tag VARCHAR(64)"))
        assert attachments.recover_interrupted_writes(sessions, settings) == 0
        # Until the previous directory is verified, a second local root would
        # create a mixed archive. Refuse both operations without losing the intent.
        with pytest.raises(ValueError, match="存储位置"):
            create_backup(settings, tmp_path / "unverified")
        with sessions() as db:
            with pytest.raises(ApiError) as error:
                attachments.create_attachment(
                    db, settings, db.get(User, 1), "mistake", 1, 1, 1, None
                )
            assert error.value.status == 503
            assert db.get(AttachmentWrite, key) is not None
        assert (settings.image_directory / key).stat().st_size == saved["size"]
    finally:
        engine.dispose()


def test_same_bucket_different_region_cannot_read_or_purge(client, tmp_path, monkeypatch):
    from app.models import AttachmentWrite

    state = client.app.state
    settings = state.settings
    headers = admin(client)
    monkeypatch.setattr(settings, "image_storage", "qiniu")
    monkeypatch.setattr(settings, "qiniu_bucket", "synthetic")
    monkeypatch.setattr(settings, "qiniu_access_key", "fixture")
    monkeypatch.setattr(settings, "qiniu_s3_region", "region-a")
    calls = []

    def bucket(storage):
        region = storage.s.qiniu_s3_region
        calls.append(region)
        return FakeBucket(tmp_path / region)

    monkeypatch.setattr(ImageStorage, "_s3_client", bucket)
    saved = retry_upload(client, headers).json()["data"]
    key = saved["key"]
    other = tmp_path / "region-b" / key
    other.parent.mkdir(parents=True)
    other.write_bytes(b"unrelated")
    calls.clear()
    with monkeypatch.context() as patch:
        patch.setattr(settings, "qiniu_s3_region", "region-b")
        view = client.get(ROOT + "/view", headers=headers, params={"key": key})
        retry = retry_upload(client, headers)
        with state.session_factory.begin() as db:
            row = _row(db, key)
            uid = row.uploader_id
            attachments.mark_deleted(row)
            db.add(
                AttachmentWrite(
                    object_key=f"mistake/{uid}/{'a' * 32}.jpg",
                    storage_backend="qiniu",
                    location_tag=row.location_tag,
                    retry_at=utcnow() - timedelta(hours=1),
                )
            )
        purged = attachments.purge_deleted_attachments(state.session_factory, settings)
        recovered = attachments.recover_interrupted_writes(state.session_factory, settings)
        with state.session_factory() as db:
            used = attachments.used_bytes(db, uid)
        assert (view.status_code, retry.status_code, purged, recovered, used, calls) == (
            503,
            503,
            0,
            0,
            saved["size"],
            [],
        )
        assert other.read_bytes() == b"unrelated"
        assert (tmp_path / "region-a" / key).stat().st_size == saved["size"]
    assert attachments.purge_deleted_attachments(state.session_factory, settings) == 1
    assert calls == ["region-a"]


@pytest.mark.parametrize("prior", ["live", "deleted", "interrupted"])
def test_unverified_directory_switch_blocks_new_local_writes(client, tmp_path, monkeypatch, prior):
    from app.models import AttachmentWrite
    from app.services.backup import create_backup

    state = client.app.state
    headers = admin(client)
    key = upload(client, ROOT + "/image", headers).json()["data"]["key"]
    with state.session_factory.begin() as db:
        row = _row(db, key)
        if prior == "deleted":
            attachments.mark_deleted(row)
        if prior == "interrupted":
            db.add(
                AttachmentWrite(
                    object_key=key,
                    storage_backend="local",
                    location_tag=row.location_tag,
                    retry_at=utcnow(),
                )
            )
            db.delete(row)
    other = tmp_path / "other"
    with monkeypatch.context() as patch:
        patch.setattr(state.settings, "image_directory", other)
        response = upload(client, ROOT + "/image", headers)
        assert response.status_code == 503
        assert not other.exists()
        with state.session_factory() as db:
            writes = list(db.scalars(select(AttachmentWrite.object_key)))
            assert writes == ([key] if prior == "interrupted" else [])
    assert upload(client, ROOT + "/image", headers).is_success
    if state.settings.is_sqlite:
        create_backup(state.settings, tmp_path / "backups", verify_restore=True)


def test_competing_first_local_directories_cannot_commit_mixed_intents(client, tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from app.errors import ApiError
    from app.models import AttachmentWrite, User
    from app.tests.test_room_sharing import account

    state = client.app.state
    peer, _ = account(client, admin(client), 88)
    barrier = Barrier(2)

    def begin(uid):
        settings = state.settings.model_copy(update={"image_directory": tmp_path / str(uid)})
        with state.session_factory() as db:
            user = db.get(User, uid)
            barrier.wait(timeout=15)
            try:
                attachments.create_attachment(db, settings, user, "mistake", 1, 1, 1, None)
            except ApiError as exc:
                return exc.status
            # Roll back the pending receipt, leaving just the durable intent.
            return 200

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(begin, [1, peer])) == [200, 503]
    with state.session_factory() as db:
        assert len(list(db.scalars(select(AttachmentWrite)))) == 1
