"""Interrupted object writes must remain discoverable even after a hard process exit."""

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.errors import ApiError
from app.models import Attachment, AttachmentWrite
from app.services import attachments
from app.services.image_storage import ImageStorage
from app.tests.test_attachment import jpeg_bytes, retry_upload
from app.tests.test_room_sharing import account, admin
from app.time import utcnow


class FakeBucket:
    """Persistent across process exits, only inside the test's upload directory."""

    def __init__(self, root):
        self.root = root

    def put_object(self, *, Bucket, Key, Body, ContentType):
        assert Bucket == "synthetic" and ContentType == "image/jpeg"
        path = self.root / Key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Body)

    def get_object(self, *, Bucket, Key):
        assert Bucket == "synthetic"
        return {"Body": (self.root / Key).open("rb")}

    def delete_object(self, *, Bucket, Key):
        assert Bucket == "synthetic"
        (self.root / Key).unlink(missing_ok=True)

    def close(self):
        pass


@pytest.fixture
def cloud_storage(tmp_path, monkeypatch):
    from app.config import Settings

    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    settings = Settings(
        _env_file=None,
        environment="test",
        image_directory=tmp_path,
        image_storage="qiniu",
        qiniu_bucket="synthetic",
        qiniu_access_key="fixture",
        qiniu_secret_key="fixture",
        qiniu_s3_region="cn-south-1",
    )
    return ImageStorage(settings)


@pytest.mark.parametrize("operation", ["save", "read_private", "presigned_url"])
@pytest.mark.parametrize("failure", ["connect", "request", "close"])
def test_cloud_client_failure_is_a_storage_error(cloud_storage, monkeypatch, operation, failure):
    storage = cloud_storage
    key = "mistake/1/" + "a" * 32 + ".jpg"
    events = []

    def step(name):
        events.append(name)
        if name == failure:
            raise RuntimeError("synthetic provider detail")

    def request(*args, **kwargs):
        step("request")
        return {"Body": jpeg_bytes()}

    def connect():
        step("connect")
        return SimpleNamespace(
            put_object=request,
            get_object=request,
            generate_presigned_url=request,
            close=lambda: step("close"),
        )

    monkeypatch.setattr(storage, "_s3_client", connect)
    with pytest.raises(ApiError) as exc:
        if operation == "save":
            storage.save(key, jpeg_bytes(), 1)
        else:
            getattr(storage, operation)(key)
    assert (exc.value.status, exc.value.code) == (502, 50201)
    assert "synthetic provider detail" not in exc.value.message
    assert events == (["connect"] if failure == "connect" else ["connect", "request", "close"])


@pytest.mark.parametrize("failure", ["read", "body_close"])
def test_cloud_read_always_closes_stream_and_client(cloud_storage, monkeypatch, failure):
    events = []

    def step(name):
        events.append(name)
        if name == failure:
            raise OSError("synthetic stream failure")
        return b"data"

    body = SimpleNamespace(read=lambda limit: step("read"), close=lambda: step("body_close"))
    bucket = SimpleNamespace(
        get_object=lambda **kwargs: {"Body": body}, close=lambda: step("client_close")
    )
    storage = cloud_storage
    monkeypatch.setattr(storage, "_s3_client", lambda: bucket)
    with pytest.raises(ApiError) as exc:
        storage.read_private("mistake/1/" + "a" * 32 + ".jpg")
    assert (exc.value.status, exc.value.code) == (502, 50201)
    assert events == ["read", "body_close", "client_close"]


def test_s3_adapter_contract_without_network(cloud_storage, monkeypatch):
    from io import BytesIO
    from urllib.parse import urlsplit

    from botocore.response import StreamingBody
    from botocore.stub import Stubber

    storage = cloud_storage
    key = "mistake/1/" + "a" * 32 + ".jpg"
    params = {"Bucket": "synthetic", "Key": key}
    data = jpeg_bytes().getvalue()
    stream = BytesIO(data)
    # Use a fresh SDK client per operation, as the adapter closes it even on error.
    create_client = storage._s3_client

    def stub_client():
        sdk = create_client()
        monkeypatch.setattr(storage, "_s3_client", lambda: sdk)
        return Stubber(sdk)

    with stub_client() as stub:
        stub.add_response("put_object", {}, {**params, "Body": data, "ContentType": "image/jpeg"})
        storage.save(key, BytesIO(data), len(data))
        stub.assert_no_pending_responses()
    with stub_client() as stub:
        stub.add_response("get_object", {"Body": StreamingBody(stream, len(data))}, params)
        assert storage.read_private(key) == data and stream.closed
        stub.assert_no_pending_responses()
    with stub_client() as stub:
        stub.add_response("delete_object", {}, params)
        storage.delete(key)
        stub.assert_no_pending_responses()
    with stub_client() as stub:
        stub.add_client_error(
            "get_object", "NoSuchKey", http_status_code=404, expected_params=params
        )
        with pytest.raises(ApiError) as exc:
            storage.read_private(key)
        assert (exc.value.status, exc.value.code) == (502, 50201)
        stub.assert_no_pending_responses()
    with stub_client():
        url = urlsplit(storage.presigned_url(key))
        assert url.scheme == "https" and url.path == "/synthetic/" + key


def test_upload_shutdown_failure_preserves_intent_and_retry(client, monkeypatch):
    from fastapi.testclient import TestClient

    uid, me = account(client, admin(client), 1)
    state = client.app.state
    settings = state.settings
    root = settings.image_directory
    monkeypatch.setattr(settings, "image_storage", "qiniu")
    monkeypatch.setattr(settings, "qiniu_access_key", "fixture")
    monkeypatch.setattr(settings, "qiniu_bucket", "synthetic")

    class LostAck(FakeBucket):
        def close(self):
            raise RuntimeError("synthetic provider detail")

    monkeypatch.setattr(ImageStorage, "_s3_client", lambda self: LostAck(root))
    result = retry_upload(TestClient(client.app, raise_server_exceptions=False), me)
    assert result.status_code == 502 and result.json()["code"] == 50201
    assert "synthetic provider detail" not in result.text
    with state.session_factory() as db:
        [intent] = db.scalars(select(AttachmentWrite)).all()
        abandoned = root / intent.object_key
        assert abandoned.is_file() and attachments.used_bytes(db, uid) == 0
        intent.retry_at = utcnow()
        db.commit()
    monkeypatch.setattr(ImageStorage, "_s3_client", lambda self: FakeBucket(root))
    saved = retry_upload(client, me).json()["data"]
    assert retry_upload(client, me).json()["data"] == saved
    assert attachments.recover_interrupted_writes(state.session_factory, settings) == 1
    assert not abandoned.exists()
    assert (root / saved["key"]).stat().st_size == saved["size"]
    with state.session_factory() as db:
        assert attachments.used_bytes(db, uid) == saved["size"]
        assert db.scalar(select(AttachmentWrite)) is None


def interrupted_write(url, directory, backend, port, phase):
    """Only the disposable test app may run this hard-exit fault injector."""
    from fastapi.testclient import TestClient
    from sqlalchemy import event
    from sqlalchemy.engine import make_url

    from app.config import Settings
    from app.main import create_app
    from app.tests.conftest import login

    root = Path(directory)
    target = make_url(url)
    if target.drivername == "sqlite":
        assert Path(target.database) == root.parent / "test.sqlite"
    else:
        assert target.drivername == "postgresql+psycopg" and target.username == "fixture"
        assert target.host is None and target.database.startswith("room_")
        assert target.query["host"].startswith("/tmp/yanshi-postgres-migration.")
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=url,
        image_directory=root,
        image_storage=backend,
        qiniu_access_key="fixture",
        qiniu_bucket="synthetic",
        storage_min_free_bytes=0,
        auth_email_domains="",
    )
    if port:
        from app.tests.test_attachment_loopback import use_loopback

        use_loopback(settings, int(port), pytest.MonkeyPatch())
    else:
        ImageStorage._s3_client = lambda self: FakeBucket(root)
    app = create_app(settings)
    assert phase in {"save", "delete"}
    operation = getattr(ImageStorage, phase)
    completed = False

    def store_then_arm(storage, key, *args):
        nonlocal completed
        operation(storage, key, *args)
        if port and phase == "save":
            assert storage.read_private(key).startswith(b"\xff\xd8")
        completed = True

    setattr(ImageStorage, phase, store_then_arm)

    @event.listens_for(app.state.engine, "commit")
    def before_driver_commit(connection):
        # The intent transaction and rate limiter must commit normally.
        # Exit after storage acknowledged the operation and the ORM flushed,
        # immediately before DBAPI commit. Do not unwind any context managers.
        if completed:
            os._exit(73 if phase == "save" else 74)

    if phase == "delete":
        attachments.recover_interrupted_writes(app.state.session_factory, settings)
    else:
        token = login(TestClient(app), "circle-1@test.com", "Circle2026!")["access_token"]

        async def observe_response(scope, receive, send):
            async def observe(message):
                if message["type"] == "http.response.start":
                    # An early response would be visible even across os._exit.
                    print("upload-response", message["status"], flush=True)
                await send(message)

            await app(scope, receive, observe)

        retry_upload(TestClient(observe_response), {"Authorization": "Bearer " + token})
    raise AssertionError("expected to reach the storage/commit boundary")


def _crash_at_commit(settings, port, phase):
    assert settings.environment == "test"
    child = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from app.tests.test_attachment_recovery import interrupted_write; "
            "interrupted_write(*sys.argv[1:])",
            settings.database_url,
            str(settings.image_directory),
            settings.image_storage,
            str(port) if port else "",
            phase,
        ],
        cwd=Path(__file__).resolve().parents[2],
        timeout=90,
        capture_output=True,
        check=False,
    )
    assert child.returncode == (73 if phase == "save" else 74), child.stderr.decode()
    assert b"upload-response" not in child.stdout


@pytest.mark.parametrize("backend", ["local", "qiniu"])
def test_recover_object_after_exit_before_commit(client, monkeypatch, backend):
    app = client.app.state
    settings = app.settings
    root = settings.image_directory
    monkeypatch.setattr(settings, "image_storage", backend)
    monkeypatch.setattr(settings, "qiniu_access_key", "fixture")
    monkeypatch.setattr(settings, "qiniu_bucket", "synthetic")
    monkeypatch.setattr(ImageStorage, "_s3_client", lambda self: FakeBucket(root))
    check_exit_before_commit(client, monkeypatch, root)


def check_exit_before_commit(client, monkeypatch, root, *, port=None):
    app = client.app.state
    settings = app.settings
    uid, me = account(client, admin(client), 1)
    _, other = account(client, admin(client), 2)
    _crash_at_commit(settings, port, "save")
    [abandoned] = list(root.glob(f"mistake/{uid}/*.jpg"))
    key = abandoned.relative_to(root).as_posix()
    with app.session_factory() as db:
        assert attachments.used_bytes(db, uid) == 0
        assert db.scalar(select(Attachment).where(Attachment.object_key == key)) is None
        assert db.get(AttachmentWrite, key) is not None
    view = "/api/v1/attachments/view"
    assert client.get(view, headers=me, params={"key": key}).status_code == 404
    # Only one encoded object fits. A phantom charge would reject the retry.
    original = abandoned.read_bytes()
    assert original.startswith(b"\xff\xd8")
    monkeypatch.setattr(settings, "storage_quota_bytes", len(original))
    saved = retry_upload(client, me).json()["data"]
    assert saved["key"] != key
    assert retry_upload(client, me).json()["data"] == saved
    assert retry_upload(client, me, "answerImages:0:mk-1").status_code == 403
    record = {"type": "mistake", "id": "mk-1", "images": [saved["key"]]}
    command = {
        "operationId": "recover-image",
        "changes": [{"id": "mk-1", "expectedRevision": 0, "record": record}],
    }
    assert client.post("/api/v1/sync/commands", headers=me, json=command).is_success
    assert attachments.recover_interrupted_writes(app.session_factory, settings) == 0
    with app.session_factory() as db:
        db.get(AttachmentWrite, key).retry_at = utcnow()
        db.commit()
    with monkeypatch.context() as patch:

        def fail(*args):
            raise OSError("transient delete error")

        patch.setattr(ImageStorage, "delete", fail)
        assert attachments.recover_interrupted_writes(app.session_factory, settings) == 0
    assert abandoned.exists()
    with app.session_factory() as db:
        intent = db.get(AttachmentWrite, key)
        assert intent.retry_at > utcnow()
        intent.retry_at = utcnow()
        db.commit()
    # The reaper also dies after DELETE but before its own commit. Retain
    # the journal and allow deleting the already absent key on the next run.
    _crash_at_commit(settings, port, "delete")
    assert not abandoned.exists()
    with app.session_factory() as db:
        assert db.get(AttachmentWrite, key) is not None
        assert attachments.used_bytes(db, uid) == saved["size"]
    assert attachments.recover_interrupted_writes(app.session_factory, settings) == 1
    assert attachments.recover_interrupted_writes(app.session_factory, settings) == 0
    assert list(root.glob(f"mistake/{uid}/*.jpg")) == [root / saved["key"]]
    response = client.get(view, headers=me, params={"key": saved["key"]})
    assert response.status_code == 200 and response.headers["cache-control"] == "private, no-store"
    assert response.content == original == (root / saved["key"]).read_bytes()
    assert len(response.content) == saved["size"]
    assert client.get(view, headers=other, params={"key": saved["key"]}).status_code == 404
    assert retry_upload(client, me).json()["data"] == saved
    with app.session_factory() as db:
        assert db.scalars(
            select(Attachment.object_key).where(Attachment.uploader_id == uid)
        ).all() == [saved["key"]]
        assert saved["key"] in attachments.referenced_keys(db, uid)
        assert attachments.used_bytes(db, uid) == saved["size"] == len(original)
        assert db.scalar(select(AttachmentWrite)) is None


@pytest.mark.parametrize("failure", ["connect", "delete", "close"])
def test_cloud_delete_failure_does_not_block_other_expired_writes(client, failure, monkeypatch):
    from botocore.exceptions import EndpointConnectionError, InvalidRegionError

    app = client.app.state
    settings = app.settings.model_copy(
        update={"qiniu_access_key": "fixture", "qiniu_bucket": "synthetic"}
    )
    root = settings.image_directory
    cloud = f"mistake/1/{'a' * 32}.jpg"
    local = f"mistake/1/{'b' * 32}.jpg"
    due = utcnow()
    with app.session_factory() as db:
        for key, backend in [(cloud, "qiniu"), (local, "local")]:
            path = root / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"interrupted")
            db.add(
                AttachmentWrite(
                    object_key=key,
                    storage_backend=backend,
                    location_tag=attachments._location(settings, backend),
                    retry_at=due,
                )
            )
        db.commit()

    class FailingBucket(FakeBucket):
        def delete_object(self, **kwargs):
            if failure == "delete":
                raise EndpointConnectionError(endpoint_url="https://synthetic.invalid")
            super().delete_object(**kwargs)

        def close(self):
            if failure == "close":
                raise RuntimeError("client shutdown failed")

    def unavailable(self):
        if failure == "connect":
            raise InvalidRegionError(region_name="bad region")
        return FailingBucket(root)

    monkeypatch.setattr(ImageStorage, "_s3_client", unavailable)
    assert attachments.recover_interrupted_writes(app.session_factory, settings) == 1
    assert not (root / local).exists()
    assert (root / cloud).exists() == (failure != "close")
    with app.session_factory() as db:
        assert db.get(AttachmentWrite, local) is None
        pending = db.get(AttachmentWrite, cloud)
        assert pending.retry_at > utcnow()
        pending.retry_at = utcnow()
        db.commit()
    monkeypatch.setattr(ImageStorage, "_s3_client", lambda self: FakeBucket(root))
    assert attachments.recover_interrupted_writes(app.session_factory, settings) == 1
    assert attachments.recover_interrupted_writes(app.session_factory, settings) == 0
    assert not (root / cloud).exists()
    with app.session_factory() as db:
        assert db.scalar(select(AttachmentWrite)) is None


def test_rollback_during_final_commit_and_cleanup_retry(client):
    from sqlalchemy import event

    from app.models import User
    from app.routers.attachments import _save

    uid, me = account(client, admin(client), 1)
    app = client.app.state
    settings = app.settings
    file = SimpleNamespace(file=jpeg_bytes(), filename="x.jpg", content_type="image/jpeg")

    def reject_commit(*args):
        raise RuntimeError("synthetic commit failure")

    with app.session_factory() as db:
        row = _save(
            db,
            settings,
            db.get(User, uid),
            "mistake",
            file,
            False,
            settings.image_max_bytes,
            "images:0:mk-1",
        )
        key = row.object_key
        event.listen(db, "before_commit", reject_commit)
        with pytest.raises(RuntimeError, match="synthetic commit failure"):
            db.commit()
        db.rollback()
    assert (settings.image_directory / key).exists()
    with app.session_factory() as db:
        assert attachments.used_bytes(db, uid) == 0
        db.get(AttachmentWrite, key).retry_at = utcnow()
        db.commit()

    def interrupted_cleanup():
        db = app.session_factory()
        event.listen(db, "before_commit", reject_commit)
        return db

    with pytest.raises(RuntimeError, match="synthetic commit failure"):
        attachments.recover_interrupted_writes(interrupted_cleanup, settings)
    assert not (settings.image_directory / key).exists()
    assert attachments.recover_interrupted_writes(app.session_factory, settings) == 1
    assert attachments.recover_interrupted_writes(app.session_factory, settings) == 0
    saved = retry_upload(client, me).json()["data"]
    with app.session_factory() as db:
        assert attachments.used_bytes(db, uid) == saved["size"]
        assert db.scalar(select(AttachmentWrite)) is None


def test_recovery_skips_committed_and_different_location(client, monkeypatch):
    import json

    from app.models import LearningRecord

    uid, me = account(client, admin(client), 1)
    app = client.app.state
    settings = app.settings
    saved = retry_upload(client, me).json()["data"]
    active = saved["key"]
    unknown = f"mistake/{uid}/{'c' * 32}.jpg"
    with app.session_factory() as db:
        db.add(
            LearningRecord(
                user_id=uid,
                id="mk-1",
                body=json.dumps({"type": "mistake", "images": [active]}),
                revision=1,
                deleted=0,
                updated_at=utcnow(),
            )
        )
        db.add(
            AttachmentWrite(
                object_key=active,
                storage_backend="local",
                location_tag=attachments._location(settings, "local"),
                retry_at=utcnow(),
            )
        )
        db.add(
            AttachmentWrite(
                object_key=unknown,
                storage_backend="local",
                location_tag="0" * 64,
                retry_at=utcnow(),
            )
        )
        db.commit()
    monkeypatch.setattr(
        ImageStorage, "delete", lambda *args: pytest.fail("unexpected physical deletion")
    )
    assert attachments.recover_interrupted_writes(app.session_factory, settings) == 0
    with app.session_factory() as db:
        assert db.get(AttachmentWrite, active) is None
        assert db.get(AttachmentWrite, unknown).retry_at > utcnow()
        assert attachments.used_bytes(db, uid) == saved["size"]
    assert client.get("/api/v1/attachments/view", headers=me, params={"key": active}).is_success


def test_downgrade_does_not_discard_an_unfinished_upload(tmp_path, monkeypatch):
    from alembic.config import Config
    from sqlalchemy import create_engine, text

    from alembic import command

    root = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "new.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(config, "d2b619a4ef83")
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO attachment_writes VALUES ('pending', 'local', 'test', CURRENT_TIMESTAMP)"
                )
            )
        with pytest.raises(RuntimeError, match="Reconcile pending"):
            command.downgrade(config, "c63de28a91f4")
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT object_key FROM attachment_writes")) == "pending"
            assert conn.scalar(text("SELECT version_num FROM alembic_version")) == "d2b619a4ef83"
    finally:
        engine.dispose()
