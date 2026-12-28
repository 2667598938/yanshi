"""恢复旧快照不得重新开放共享和已删除文件。"""

import sqlite3
from contextlib import closing
from zipfile import ZipFile

import pytest

from app.infra.services.backup import create_backup, verify_and_restore
from app.models import Attachment
from app.tests.test_room_grants import grant, pair
from app.time import utcnow


def deletion(client, tmp_path):
    settings = client.app.state.settings
    owner, _, room = pair(client)
    before = grant(client, owner, room["id"], ["task_title"])
    key = "mistake/1/removed.jpg"
    path = settings.image_directory / key
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(b"local fixture")
    with client.app.state.session_factory.begin() as db:
        db.add(Attachment(object_key=key, uploader_id=1, biz_type="mistake", size_bytes=13))
    old = create_backup(settings, tmp_path)
    with client.app.state.session_factory.begin() as db:
        db.query(Attachment).one().deleted_at = utcnow()
    grant(client, owner, room["id"], [])
    return old, create_backup(settings, tmp_path), key, before["revision"]


def test_backup_does_not_pack_deleted_bytes(client, tmp_path):
    old, later, key, _ = deletion(client, tmp_path)
    with ZipFile(old) as a, ZipFile(later) as b:
        assert "uploads/" + key in a.namelist()
        assert "uploads/" + key not in b.namelist()


def test_older_restore_reconciles_with_trusted_reference(client, tmp_path):
    old, later, key, rev = deletion(client, tmp_path)
    target = tmp_path / "isolated"
    with pytest.raises(ValueError, match="较新"):
        verify_and_restore(later, target, privacy_reference=old)
    assert not target.exists()
    report = verify_and_restore(old, target, privacy_reference=later)
    assert report["privacy"]["files_removed"] == 1
    assert not (target / "uploads" / key).exists()
    with closing(sqlite3.connect(target / "database.sqlite")) as db:
        assert db.execute("select deleted_at from attachments").fetchone()[0]
        assert not db.execute(
            "select 1 from room_members where share_revision=? or share_grant is not null", (rev,)
        ).fetchone()
    assert (client.app.state.settings.image_directory / key).is_file()
    assert verify_and_restore(old)["files"]["uploads/" + key]


def test_followup_deletions_are_scoped_and_monotone(client, tmp_path):
    from app.models import LearningRecord, UserAuth
    from app.tests.test_group_v1 import push
    from app.tests.test_sync import op_id, send

    settings = client.app.state.settings
    first, other, _ = pair(client)
    for account, title in [(first, "已撤回的内容"), (other, "他人同键保留")]:
        push(client, account, [{"type": "task", "id": "same", "title": title}])
    key = "mistake/1/later.jpg"
    path = settings.image_directory / key
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(b"later")
    with client.app.state.session_factory.begin() as db:
        db.add(Attachment(object_key=key, uploader_id=1, biz_type="mistake", size_bytes=5))
        db.add(UserAuth(user_id=1, provider="qq", provider_uid="legacy"))
    old = create_backup(settings, tmp_path)
    ref = create_backup(settings, tmp_path)
    assert send(
        client, first, op_id(), [{"id": "same", "record": None, "expectedRevision": 1}]
    ).is_success
    with client.app.state.session_factory.begin() as db:
        db.query(Attachment).one().deleted_at = utcnow()
        db.delete(db.query(UserAuth).one())
        assert db.get(LearningRecord, (1, "same")).deleted
    later = create_backup(settings, tmp_path)
    target = tmp_path / "followup"
    with pytest.raises(ValueError, match="较新"):
        verify_and_restore(old, target, privacy_reference=later, privacy_updates=[ref])
    assert not target.exists()
    report = verify_and_restore(old, target, privacy_reference=ref, privacy_updates=[later])
    assert report["privacy"]["files_removed"] == 1
    assert not (target / "uploads" / key).exists()
    with closing(sqlite3.connect(target / "database.sqlite")) as db:
        assert not db.execute("SELECT 1 FROM user_auth").fetchone()
        assert db.execute(
            "SELECT deleted,body,revision FROM learning_records WHERE user_id=1 AND id='same'"
        ).fetchone() == (1, "null", 2)
        assert (
            "他人同键保留"
            in db.execute(
                "SELECT body FROM learning_records WHERE user_id<>1 AND id='same'"
            ).fetchone()[0]
        )
        assert not db.execute(
            "SELECT 1 FROM learning_operations WHERE result LIKE '%已撤回的内容%'"
        ).fetchone()
        assert (
            db.execute(
                "SELECT revision FROM learning_changes WHERE user_id=1 AND record_id='same' ORDER BY id DESC"
            ).fetchone()[0]
            == 2
        )


@pytest.mark.parametrize("with_reference", [False, True])
def test_restored_copy_never_contacts_source_storage_or_jobs(
    client, tmp_path, monkeypatch, with_reference
):
    from app.infra.services import maintenance
    from app.infra.services.attachments import purge_deleted_attachments
    from app.infra.services.image_storage import ImageStorage
    from app.main import create_app
    from app.models import User
    from app.modules.notifications.services.messages import create_message

    settings = client.app.state.settings
    keys = [f"mistake/1/{i:032x}.jpg" for i in range(4)]
    original = settings.image_directory / keys[3]
    original.parent.mkdir(parents=True)
    original.write_bytes(b"original")
    with client.app.state.session_factory.begin() as db:
        for i, key in enumerate(keys):
            db.add(
                Attachment(
                    object_key=key,
                    uploader_id=1,
                    biz_type="mistake",
                    storage_backend="local" if i == 3 else "qiniu",
                    deleted_at=utcnow() if i >= 2 else None,
                )
            )
        create_message(
            db, db.get(User, 1), "system", "合成", "旧邮件", email=True, settings=settings
        )
    old = create_backup(settings, tmp_path)
    with client.app.state.session_factory.begin() as db:
        db.query(Attachment).filter_by(object_key=keys[1]).one().deleted_at = utcnow()
    ref = create_backup(settings, tmp_path) if with_reference else None
    target = tmp_path / "copy"
    report = verify_and_restore(old, target, privacy_reference=ref)
    inherited = settings.model_copy(
        update={
            "database_url": "sqlite:///" + str(target / "database.sqlite"),
            "image_storage": "qiniu",
        }
    )
    calls = []
    monkeypatch.setattr(ImageStorage, "delete", lambda self, key: calls.append(key))
    monkeypatch.setattr(maintenance, "deliver", lambda *args: calls.append("mail"))
    monkeypatch.setattr(maintenance, "refresh_model_catalogs", lambda *args: calls.append("ai"))
    copy = create_app(inherited)
    try:
        factory = copy.state.session_factory
        maintenance.run_maintenance(factory, inherited, "synthetic")
        maintenance.deliver_email_jobs(factory, inherited)
        purge_deleted_attachments(factory, inherited)
        assert calls == []
        assert report["isolation"]["external_objects"] == 3
        assert copy.state.settings.image_directory == target / "uploads"
        assert copy.state.settings.image_storage == "local"
        assert inherited.image_storage == "qiniu"
        assert original.read_bytes() == b"original"
        with factory() as db:
            external = db.query(Attachment).filter_by(storage_backend="isolated").all()
            assert len(external) == 3
            assert all(row.deleted_at for row in external)
        with client.app.state.session_factory() as db:
            assert db.query(Attachment).filter_by(storage_backend="qiniu").count() == 3
    finally:
        copy.state.engine.dispose()


def test_revoked_registration_proof_cannot_return_in_copy(client, tmp_path):
    from app.models.account import RegistrationProof
    from app.tests.test_identity_consent import REGISTER, pending

    uid = client.post(REGISTER, json=pending(client)).json()["data"]["user_id"]
    settings = client.app.state.settings
    old = create_backup(settings, tmp_path)
    with client.app.state.session_factory.begin() as db:
        db.query(RegistrationProof).filter_by(user_id=uid).delete()
    ref = create_backup(settings, tmp_path)
    target = tmp_path / "proof"
    verify_and_restore(old, target, privacy_reference=ref)
    with closing(sqlite3.connect(target / "database.sqlite")) as db:
        assert not db.execute(
            "SELECT 1 FROM registration_proofs WHERE user_id=?", (uid,)
        ).fetchone()
        assert db.execute("SELECT status FROM users WHERE id=?", (uid,)).fetchone() == ("banned",)


def test_delete_then_recreate_between_full_backups(client, tmp_path):
    from app.tests.test_group_v1 import push
    from app.tests.test_sync import op_id, send, task

    settings = client.app.state.settings
    first, other, _ = pair(client)
    push(client, first, [task("same", "旧内容不可恢复"), task("kept", "保留普通修改")])
    push(client, other, [task("same", "他人的同名记录")])
    old = create_backup(settings, tmp_path)
    for version in (1, 2):
        changes = [
            {
                "id": "same",
                "record": None if version == 1 else task("same", "重新创建"),
                "expectedRevision": version,
            },
            {"id": "kept", "record": task("kept", f"编辑{version}"), "expectedRevision": version},
        ]
        assert send(client, first, op_id(), changes).is_success
    ref = create_backup(settings, tmp_path)
    target = tmp_path / "recreated"
    info = verify_and_restore(old, target, privacy_reference=ref)
    assert info["privacy"]["records_deleted"] == 1
    with closing(sqlite3.connect(target / "database.sqlite")) as db:
        assert db.execute(
            "SELECT deleted,body,revision FROM learning_records WHERE user_id=1 AND id='same'"
        ).fetchone() == (1, "null", 2)
        assert not db.execute(
            "SELECT 1 FROM learning_operations WHERE result LIKE '%旧内容不可恢复%'"
        ).fetchone()
        assert (
            db.execute(
                "SELECT count(*) FROM learning_records WHERE deleted=0 AND (id='kept' OR id='same')"
            ).fetchone()[0]
            == 2
        )


def test_changed_consent_version_quarantines_older_binding(client, tmp_path):
    from app.models.account import RegistrationProof
    from app.tests.test_identity_consent import REGISTER, pending

    uid = client.post(REGISTER, json=pending(client)).json()["data"]["user_id"]
    settings = client.app.state.settings
    old = create_backup(settings, tmp_path)
    with client.app.state.session_factory.begin() as db:
        db.query(RegistrationProof).filter_by(user_id=uid).one().legal_version = "changed"
    target = tmp_path / "changed"
    verify_and_restore(old, target, privacy_reference=create_backup(settings, tmp_path))
    with closing(sqlite3.connect(target / "database.sqlite")) as db:
        assert db.execute("SELECT status FROM users WHERE id=?", (uid,)).fetchone() == ("banned",)


def test_plain_restore_requires_fresh_login_in_each_generation(client, tmp_path):
    from fastapi.testclient import TestClient

    from app.main import create_app
    from app.modules.account.services.security import REFRESH_COOKIE
    from app.tests.conftest import login
    from app.tests.test_identity_consent import EMAIL, PROFILE
    from app.tests.test_owner_recovery import RESET, issue, setup

    member, owner, body = setup(client)
    _, payload = issue(client, owner, body)
    settings = client.app.state.settings
    me = "/api/v1/auth/me"
    old = member
    cookie = client.cookies[REFRESH_COOKIE]
    for generation in range(2):
        archive = create_backup(settings, tmp_path / "archives")
        target = tmp_path / str(generation)
        info = verify_and_restore(archive, target)
        assert "privacy" not in info
        url = "sqlite:///" + str(target / "database.sqlite")
        copy = create_app(settings.model_copy(update={"database_url": url}))
        try:
            with TestClient(copy) as recovered:
                assert recovered.get(me, headers=old).status_code == 401
                refresh = recovered.post("/api/v1/auth/refresh", json={"refresh_token": cookie})
                assert refresh.status_code == 401
                assert recovered.post(RESET, json=payload).status_code == 400
                with closing(sqlite3.connect(target / "database.sqlite")) as db:
                    assert db.execute("SELECT status FROM recovery_requests").fetchall() == [
                        ("revoked",)
                    ]
                    assert not db.execute(
                        "SELECT 1 FROM refresh_tokens WHERE revoked_at IS NULL"
                    ).fetchone()
                    assert not db.execute(
                        "SELECT 1 FROM room_members WHERE sharing_confirmed"
                    ).fetchone()
                    assert not db.execute(
                        "SELECT 1 FROM users WHERE NOT is_private_mode"
                    ).fetchone()
                fresh = login(recovered, EMAIL, PROFILE["password"])
                assert fresh["user"]["id"] == body["user_id"]
                old = {"Authorization": "Bearer " + fresh["access_token"]}
                cookie = recovered.cookies[REFRESH_COOKIE]
                assert recovered.get(me, headers=old).is_success
                assert client.get(me, headers=old).status_code == 401
                settings = copy.state.settings
        finally:
            copy.state.engine.dispose()
    assert client.get(me, headers=member).is_success
    assert client.post(RESET, json=payload).is_success


def test_copy_does_not_reuse_source_channels_or_signing_key(client, tmp_path, monkeypatch):
    from app.main import create_app

    settings = client.app.state.settings
    target = tmp_path / "copy"
    verify_and_restore(create_backup(settings, tmp_path), target)
    monkeypatch.setenv("COMMERCE_ONLINE_ENABLED", "true")
    inherited = settings.model_copy(
        update={
            "database_url": "sqlite:///" + str(target / "database.sqlite"),
            "jwt_secret": client.app.state.secret,
            "ai_key_enc_secret": "synthetic",
            "workspace_subject": "synthetic",
            "owner_subject": "synthetic",
            "auth_channels": "email,phone,github",
            "github_client_secret": "synthetic",
            "sms_provider": "tencent",
            "smtp_password": "synthetic",
            "commerce_online_enabled": True,
            "commerce_payment_mode": "wechat",
            "ai_isolated_wallet_enabled": True,
            "room_sfu_enabled": True,
        }
    )
    copy = create_app(inherited)
    try:
        cfg = copy.state.settings
        assert copy.state.secret and copy.state.secret != client.app.state.secret
        assert not cfg.ai_key_enc_secret and not cfg.ai_isolated_wallet_ready
        assert cfg.workspace_operators == [] and not cfg.owner_subject and not cfg.workspace_subject
        assert cfg.auth_channels == "email" and not cfg.github_client_secret
        assert not cfg.smtp_password and not cfg.sms_provider and not cfg.room_sfu_enabled
        assert not cfg.commerce_online_enabled and cfg.commerce_payment_mode == "disabled"
        assert inherited.commerce_online_enabled and inherited.owner_subject
    finally:
        copy.state.engine.dispose()


def test_rebackup_of_copy_ignores_original_upload_directory(client, tmp_path):
    settings = client.app.state.settings
    settings.image_directory.mkdir(parents=True, exist_ok=True)
    target = tmp_path / "copy"
    verify_and_restore(create_backup(settings, tmp_path), target)
    (settings.image_directory / "source-only.jpg").write_bytes(b"source")
    uploads = target / "uploads"
    uploads.mkdir(exist_ok=True)
    (uploads / "local.jpg").write_bytes(b"local")
    inherited = settings.model_copy(
        update={"database_url": "sqlite:///" + str(target / "database.sqlite")}
    )
    with ZipFile(create_backup(inherited, tmp_path)) as archive:
        assert "uploads/source-only.jpg" not in archive.namelist()
        assert archive.read("uploads/local.jpg") == b"local"


def _mixed_storage(client, tmp_path):
    settings = client.app.state.settings
    keys = [f"mistake/1/{i:032x}.jpg" for i in range(3)]
    with client.app.state.session_factory.begin() as db:
        for key, backend in zip(keys, ("qiniu", "local", "local"), strict=True):
            source = settings.image_directory / key
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_bytes(b"synthetic")
            db.add(
                Attachment(
                    object_key=key,
                    uploader_id=1,
                    biz_type="mistake",
                    storage_backend=backend,
                    size_bytes=9,
                    deleted_at=utcnow() if key == keys[2] else None,
                )
            )
    return settings, keys, create_backup(settings, tmp_path / "archives")


def test_backup_excludes_local_shadows_of_remote_objects(client, tmp_path):
    settings, keys, archive = _mixed_storage(client, tmp_path)
    with ZipFile(archive) as z:
        assert [p for p in z.namelist() if p.startswith("uploads/")] == ["uploads/" + keys[1]]
    assert all((settings.image_directory / key).is_file() for key in keys)


def test_old_archive_does_not_publish_shadow_or_deleted_bytes(client, tmp_path):
    import hashlib
    import json

    settings, keys, archive = _mixed_storage(client, tmp_path)
    # 构造旧格式制品，校验清单与实际内容一致，但含有不应发布的本地残留。
    old = tmp_path / "legacy.zip"
    with ZipFile(archive) as z, ZipFile(old, "w") as legacy:
        manifest = json.loads(z.read("manifest.json"))
        legacy.writestr("database.sqlite", z.read("database.sqlite"))
        for key in keys:
            name = "uploads/" + key
            data = (settings.image_directory / key).read_bytes()
            legacy.writestr(name, data)
            manifest["files"][name] = {
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
            }
        legacy.writestr("manifest.json", json.dumps(manifest))
    target = tmp_path / "restored"
    report = verify_and_restore(old, target)
    assert (target / "uploads" / keys[1]).read_bytes() == b"synthetic"
    assert not (target / "uploads" / keys[0]).exists()
    assert not (target / "uploads" / keys[2]).exists()
    assert report["isolation"]["files_removed"] == 2
    assert all((settings.image_directory / key).is_file() for key in keys)
