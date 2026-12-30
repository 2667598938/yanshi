import json
import sqlite3
import subprocess
import sys
import zipfile
from contextlib import closing
from pathlib import Path

import pytest

from app.models import Attachment
from app.services.backup import create_backup, verify_and_restore


def test_backup_integrity_restore_and_no_overwrite(client, tmp_path):
    settings = client.app.state.settings
    settings.image_directory.mkdir(parents=True, exist_ok=True)
    (settings.image_directory / "sample.jpg").write_bytes(b"local-image-fixture")
    path = create_backup(settings, tmp_path / "backups")
    assert verify_and_restore(path)["objects_included"]
    target = tmp_path / "restored"
    verify_and_restore(path, target)
    assert (target / "database.sqlite").is_file()
    assert (target / "uploads" / "sample.jpg").read_bytes() == b"local-image-fixture"
    with pytest.raises(ValueError, match="禁止覆盖"):
        verify_and_restore(path, target)
    settings.image_storage = "qiniu"
    cloud_backup = create_backup(settings, tmp_path / "backups")
    cloud_manifest = verify_and_restore(cloud_backup)
    assert not cloud_manifest["objects_included"]
    assert cloud_manifest["local_objects_included"]
    assert set(cloud_manifest["files"]) == {"database.sqlite", "uploads/sample.jpg"}


def test_restore_rejects_tampering_and_traversal_without_partial_output(client, tmp_path):
    path = create_backup(client.app.state.settings, tmp_path / "backups")
    corrupt = tmp_path / "corrupt.zip"
    with zipfile.ZipFile(path) as original, zipfile.ZipFile(corrupt, "w") as archive:
        for name in original.namelist():
            archive.writestr(
                name, b"corrupted" if name == "database.sqlite" else original.read(name)
            )
    target = tmp_path / "bad-restore"
    with pytest.raises(ValueError, match="校验失败"):
        verify_and_restore(corrupt, target)
    assert not target.exists()
    attack = tmp_path / "attack.zip"
    with zipfile.ZipFile(attack, "w") as archive:
        archive.writestr("../escape", "bad")
        archive.writestr("manifest.json", json.dumps({"format": 1, "files": {}}))
    with pytest.raises(ValueError, match="非法路径"):
        verify_and_restore(attack, target)
    assert not (tmp_path / "escape").exists()


@pytest.mark.parametrize("local_content", [None, b"truncated"])
def test_backup_reports_missing_or_truncated_registered_local_objects(
    client, tmp_path, local_content
):
    settings = client.app.state.settings
    key = "mistake/1/00000000000000000000000000000001.jpg"
    with client.app.state.session_factory.begin() as db:
        db.add(
            Attachment(
                object_key=key,
                storage_backend="local",
                uploader_id=1,
                biz_type="mistake",
                size_bytes=len(b"complete synthetic image"),
            )
        )
    if local_content is not None:
        image = settings.image_directory / key
        image.parent.mkdir(parents=True)
        image.write_bytes(local_content)
    backup_dir = tmp_path / "backups"
    with pytest.raises(ValueError, match="本地附件"):
        create_backup(settings, backup_dir)
    assert not list(backup_dir.glob("yanshi-backup-*.zip"))


def test_release_backup_checks_recovery_before_pruning(client, tmp_path, monkeypatch):
    settings = client.app.state.settings
    monkeypatch.setenv("DATABASE_URL", settings.database_url)
    monkeypatch.setenv("IMAGE_DIRECTORY", str(settings.image_directory))
    monkeypatch.setenv("IMAGE_STORAGE", "local")
    server = Path(__file__).resolve().parents[2]
    output = tmp_path / "backups"
    command = [
        sys.executable,
        "scripts/backup.py",
        "--output",
        str(output),
        "--keep",
        "1",
        "--verify-restore",
    ]

    result = subprocess.run(command, cwd=server, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert "隔离恢复校验通过" in result.stdout
    [verified] = output.glob("yanshi-backup-*.zip")
    assert verify_and_restore(verified)["objects_included"]
    assert sorted(output.iterdir()) == [verified]

    with closing(sqlite3.connect(client.app.state.engine.url.database)) as db:
        db.executescript(
            "CREATE TABLE parent_fixture(id INTEGER PRIMARY KEY);"
            "CREATE TABLE child_fixture(parent_id INTEGER REFERENCES parent_fixture(id));"
            "INSERT INTO child_fixture(parent_id) VALUES (1);"
        )

    rejected = subprocess.run(command, cwd=server, capture_output=True, text=True, timeout=10)
    assert rejected.returncode == 1
    assert "数据库外键校验失败" in rejected.stderr
    assert list(output.glob("yanshi-backup-*.zip")) == [verified]
    [unverified] = output.glob("yanshi-backup-*.zip.unverified")
    assert sorted(output.iterdir()) == [verified, unverified]


@pytest.mark.parametrize("omission", ["missing", "short"])
def test_restore_checks_database_even_if_manifest_matches_zip(client, tmp_path, omission):
    """A legacy snapshot may have missed an image before computing its manifest."""
    import hashlib

    from app.tests.conftest import login
    from app.tests.test_attachment import ADMIN, ah, upload

    settings = client.app.state.settings
    headers = ah(login(client, **ADMIN)["access_token"])
    key = upload(client, "/api/v1/attachments/image", headers, biz="mistake").json()["data"]["key"]
    archive = create_backup(settings, tmp_path / "backups")
    legacy = tmp_path / "incomplete.zip"
    item = "uploads/" + key
    with zipfile.ZipFile(archive) as source, zipfile.ZipFile(legacy, "w") as dest:
        manifest = json.loads(source.read("manifest.json"))
        for name in manifest["files"]:
            if name != item:
                dest.writestr(name, source.read(name))
        if omission == "missing":
            del manifest["files"][item]
        else:
            data = source.read(item)[:-1]
            manifest["files"][item] = {
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
            dest.writestr(item, data)
        dest.writestr("manifest.json", json.dumps(manifest))
    target = tmp_path / "never-created"
    for destination in [None, target]:
        with pytest.raises(ValueError, match="本地附件"):
            verify_and_restore(legacy, destination)
        assert not target.exists()


def test_backup_retains_order_evidence_despite_old_deletion_marker(client, tmp_path):
    from sqlalchemy import select

    from app.services.attachments import mark_deleted
    from app.tests.test_attachment import upload
    from app.tests.test_attachment_retention import ROOT, manual_order

    settings = client.app.state.settings
    _, _, buyer, url = manual_order(client)
    proof, unused = [
        upload(client, ROOT + "/image", buyer, biz="proof").json()["data"]["key"] for _ in range(2)
    ]
    assert client.post(url + "/proof", headers=buyer, json={"proof_keys": [proof]}).is_success
    with client.app.state.session_factory.begin() as db:
        for row in db.scalars(select(Attachment).where(Attachment.object_key.in_([proof, unused]))):
            mark_deleted(row)
    # Interrupted physical cleanup of an unreferenced row must not block backups.
    (settings.image_directory / unused).unlink()
    local = settings.image_directory / proof
    original = local.read_bytes()
    output = tmp_path / "backups"
    good = create_backup(settings, output, verify_restore=True)
    local.unlink()
    with pytest.raises(ValueError, match="本地附件"):
        create_backup(settings, output, verify_restore=True)
    assert list(output.glob("*.zip")) == [good]
    recovered = tmp_path / "restored"
    verify_and_restore(good, recovered)
    assert (recovered / "uploads" / proof).read_bytes() == original
    with closing(sqlite3.connect(recovered / "database.sqlite")) as db:
        keys = db.execute("SELECT proof_keys FROM commerce_manual_orders").fetchone()[0]
        assert json.loads(keys) == [proof]
        assert db.execute(
            "SELECT deleted_at FROM attachments WHERE object_key=?", (proof,)
        ).fetchone()[0]


def test_scheduled_backup_checks_restore_before_pruning():
    import shlex

    root = Path(__file__).resolve().parents[3]
    script = (root / "deploy/aliyun/backup.sh").read_text()
    args = shlex.split(
        next(line for line in script.splitlines() if "python scripts/backup.py" in line)
    )
    assert "--verify-restore" in args


@pytest.mark.parametrize("has_owner", [False, True])
def test_older_schema_without_business_tables_retains_marked_objects(client, tmp_path, has_owner):
    legacy = tmp_path / "legacy.sqlite"
    settings = client.app.state.settings.model_copy(
        update={"database_url": "sqlite:///" + legacy.as_posix()}
    )
    key = "proof/1/" + "b" * 32 + ".jpg"
    with closing(sqlite3.connect(legacy)) as db:
        columns = (
            ", uploader_id INTEGER DEFAULT 1, biz_type TEXT DEFAULT 'proof'" if has_owner else ""
        )
        db.execute(
            "CREATE TABLE attachments (object_key TEXT, storage_backend TEXT, size_bytes INTEGER, deleted_at TEXT"
            + columns
            + ")"
        )
        db.execute(
            "INSERT INTO attachments (object_key, storage_backend, size_bytes, deleted_at) VALUES (?, 'local', 3, CURRENT_TIMESTAMP)",
            (key,),
        )
        db.commit()
    with pytest.raises(ValueError, match="本地附件"):
        create_backup(settings, tmp_path / "backups")
    image = settings.image_directory / key
    image.parent.mkdir(parents=True, exist_ok=True)
    image.write_bytes(b"old")
    path = create_backup(settings, tmp_path / "backups", verify_restore=True)
    assert verify_and_restore(path)["objects_included"]


def test_restored_room_roles_code_and_audits_match_accepted_transfer(client, tmp_path):
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session

    from app.models import Audit, Room, User
    from app.models.room import RoomTransfer
    from app.services.room import room_state
    from app.tests.test_room_sharing import account, admin, join, room

    setup = admin(client)
    source, a = account(client, setup, 48)
    target, b = account(client, setup, 49)
    before = room(client, a)
    join(client, b, before)
    path = f"/api/v1/rooms/{before['id']}"
    offer = client.post(
        path + "/transfer", headers=a, json={"to_account": target, "expected_revision": 0}
    ).json()["data"]
    assert client.post(
        f"/api/v1/room-transfers/{offer['id']}/accept",
        headers=b,
        json={"expected_revision": offer["revision"]},
    ).is_success
    new_code = client.get(path, headers=b).json()["data"]["room"]["code"]
    assert new_code and new_code != before["code"]
    settings = client.app.state.settings
    archive = create_backup(settings, tmp_path / "backups", verify_restore=True)
    restored = tmp_path / "isolated"
    verify_and_restore(archive, restored)
    engine = create_engine("sqlite:///" + (restored / "database.sqlite").as_posix())
    try:
        with Session(engine) as db:
            db.info["settings"] = settings
            group = db.get(Room, before["id"])
            for uid, role, code in [(source, "member", ""), (target, "owner", new_code)]:
                state = room_state(db, db.get(User, uid), group)
                assert state["room"]["my_role"] == role
                assert state["room"]["code"] == code
                assert state["room"]["owner"]["id"] == target
            assert db.get(RoomTransfer, offer["id"]).state == "accepted"
            assert sorted(
                db.scalars(select(Audit.user_id).where(Audit.action == "room.transfer.accept"))
            ) == sorted([source, target])
    finally:
        engine.dispose()


def test_backup_requires_archived_campaign_image_with_old_deletion_marker(client, tmp_path):
    from sqlalchemy import select

    from app.models import MarketingCampaign
    from app.services.attachments import mark_deleted, purge_deleted_attachments
    from app.tests.conftest import login
    from app.tests.test_attachment import ADMIN, ah, upload
    from app.tests.test_marketing import create_campaign

    state = client.app.state
    headers = ah(login(client, **ADMIN)["access_token"])
    key = upload(client, "/api/v1/attachments/image", headers, biz="school").json()["data"]["key"]
    campaign = create_campaign(client, headers)
    with state.session_factory.begin() as db:
        row = db.get(MarketingCampaign, campaign["id"])
        row.status = "archived"
        row.banner_key = key
        mark_deleted(db.scalar(select(Attachment).where(Attachment.object_key == key)))
    local = state.settings.image_directory / key
    original = local.read_bytes()
    assert purge_deleted_attachments(state.session_factory, state.settings) == 0
    output = tmp_path / "backups"
    archive = create_backup(state.settings, output, verify_restore=True)
    local.unlink()
    with pytest.raises(ValueError, match="本地附件"):
        create_backup(state.settings, output, verify_restore=True)
    restored = tmp_path / "restored"
    verify_and_restore(archive, restored)
    assert (restored / "uploads" / key).read_bytes() == original
    with closing(sqlite3.connect(restored / "database.sqlite")) as db:
        assert db.execute(
            "SELECT banner_key FROM marketing_campaigns WHERE id=?", (campaign["id"],)
        ).fetchone() == (key,)
