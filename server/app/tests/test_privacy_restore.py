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
