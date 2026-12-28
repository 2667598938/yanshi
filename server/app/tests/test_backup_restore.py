import json
import sqlite3
import subprocess
import sys
import zipfile
from contextlib import closing
from pathlib import Path

import pytest

from app.infra.services.backup import create_backup, verify_and_restore
from app.models import Attachment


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


def test_copy_backup_retention_cannot_prune_source(client, tmp_path, monkeypatch):
    settings = client.app.state.settings
    source = tmp_path / "original"
    first = create_backup(settings, source)
    target = tmp_path / "isolated"
    verify_and_restore(first, target)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///" + str(target / "database.sqlite"))
    monkeypatch.setenv("IMAGE_DIRECTORY", str(settings.image_directory))
    command = [sys.executable, "scripts/backup.py", "--keep", "1", "--verify-restore"]
    refused = subprocess.run([*command, "--output", str(source)], capture_output=True, timeout=20)
    assert refused.returncode == 1
    assert sorted(source.iterdir()) == [first]
    for _ in range(2):
        subprocess.run(command, capture_output=True, check=True, timeout=20)
    [second] = (target / "backups").glob("yanshi-backup-*.zip")
    assert verify_and_restore(second)["storage"] == "local"
    assert sorted(source.iterdir()) == [first]


@pytest.mark.parametrize("replacement", [None, b"short"])
def test_restore_checks_registered_local_bytes_against_database(client, tmp_path, replacement):
    import hashlib

    settings = client.app.state.settings
    key = "mistake/1/00000000000000000000000000000002.jpg"
    image = settings.image_directory / key
    image.parent.mkdir(parents=True)
    image.write_bytes(b"synthetic image")
    with client.app.state.session_factory.begin() as db:
        db.add(Attachment(object_key=key, uploader_id=1, biz_type="mistake", size_bytes=15))
    path = create_backup(settings, tmp_path)
    legacy = tmp_path / "incomplete.zip"
    with zipfile.ZipFile(path) as original, zipfile.ZipFile(legacy, "w") as archive:
        manifest = json.loads(original.read("manifest.json"))
        archive.writestr("database.sqlite", original.read("database.sqlite"))
        name = "uploads/" + key
        if replacement is None:
            del manifest["files"][name]
        else:
            manifest["files"][name] = {
                "bytes": len(replacement),
                "sha256": hashlib.sha256(replacement).hexdigest(),
            }
            archive.writestr(name, replacement)
        archive.writestr("manifest.json", json.dumps(manifest))
    for target in (None, tmp_path / "incomplete"):
        with pytest.raises(ValueError, match="本地附件"):
            verify_and_restore(legacy, target)
    assert not (tmp_path / "incomplete").exists()
    assert image.read_bytes() == b"synthetic image"
