"""最后一份完整备份之后的撤销只按同源、精确绑定的删除证据收紧。"""

import hashlib
import json
import sqlite3
from contextlib import closing

import pytest

from app.infra.services.backup import create_backup, verify_and_restore
from app.models import Attachment
from app.tests.test_group_v1 import push
from app.tests.test_room_grants import pair
from app.tests.test_sync import op_id, send, task


def test_deletion_evidence_after_last_archive(client, tmp_path):
    settings = client.app.state.settings
    first, other, _ = pair(client)
    for who, title in [(first, "旧私密任务"), (other, "另一个账号")]:
        push(client, who, [task("same", title), task("gone", title), task("keep", "仍保留")])
    key = "mistake/1/" + "8" * 32 + ".jpg"
    path = settings.image_directory / key
    path.parent.mkdir(parents=True)
    path.write_bytes(b"keep original")
    with client.app.state.session_factory.begin() as db:
        db.add(Attachment(object_key=key, uploader_id=1, biz_type="mistake", size_bytes=13))
    old = create_backup(settings, tmp_path)
    ref = create_backup(settings, tmp_path)
    assert send(
        client,
        first,
        op_id(),
        [{"id": k, "record": None, "expectedRevision": 1} for k in ("same", "gone")],
    ).is_success
    assert send(
        client,
        first,
        op_id(),
        [{"id": "same", "record": task("same", "重建"), "expectedRevision": 2}],
    ).is_success
    with client.app.state.session_factory.begin() as db:
        db.delete(db.query(Attachment).one())
    baseline = tmp_path / "before"
    verify_and_restore(old, baseline, privacy_reference=ref)
    assert (baseline / "uploads" / key).exists()

    from app.infra.services.backup import export_deletions

    evidence = tmp_path / "withdrawals.json"
    digest = export_deletions(settings, ref, evidence)
    assert digest == hashlib.sha256(evidence.read_bytes()).hexdigest()
    assert "旧私密任务" not in evidence.read_text()
    with pytest.raises(FileExistsError):
        export_deletions(settings, ref, evidence)
    target = tmp_path / "after"
    opts = dict(privacy_reference=ref, deletions=evidence, deletions_sha256=digest)
    with pytest.raises(ValueError, match="摘要"):
        verify_and_restore(old, target, **(opts | {"deletions_sha256": "0" * 64}))
    data = json.loads(evidence.read_bytes())
    for changes in [
        {"reference": "0" * 64},
        {"attachments": [[2, key]]},
        {"records": [[1, "gone", 1]]},
    ]:
        bad = tmp_path / "bad.json"
        bad.write_text(json.dumps(data | changes))
        with pytest.raises(ValueError, match="删除"):
            verify_and_restore(
                old,
                target,
                privacy_reference=ref,
                deletions=bad,
                deletions_sha256=hashlib.sha256(bad.read_bytes()).hexdigest(),
            )
        assert not target.exists()
    info = verify_and_restore(old, target, **opts)["privacy"]
    assert info["files_removed"] == 1 and info["records_deleted"] == 2
    assert info["deletions_sha256"] == digest
    assert not (target / "uploads" / key).exists() and path.read_bytes() == b"keep original"
    with closing(sqlite3.connect(target / "database.sqlite")) as db:
        assert db.execute(
            "SELECT user_id,id,body,revision FROM learning_records WHERE deleted=1 ORDER BY id"
        ).fetchall() == [(1, "gone", "null", 2), (1, "same", "null", 2)]
        assert (
            db.execute(
                "SELECT count(*) FROM learning_records WHERE id='keep' AND deleted=0"
            ).fetchone()[0]
            == 2
        )
        assert not db.execute(
            "SELECT 1 FROM learning_operations WHERE result LIKE '%旧私密任务%'"
        ).fetchone()
        assert db.execute(
            "SELECT 1 FROM learning_records WHERE user_id<>1 AND body LIKE '%另一个账号%'"
        ).fetchone()


def test_export_rejects_stale_or_isolated_source(client, tmp_path):
    from app.infra.services.backup import export_deletions
    from app.models import LearningRecord
    from app.tests.test_sync import headers

    who = headers(client)
    push(client, who, [task("only")])
    settings = client.app.state.settings
    ref = create_backup(settings, tmp_path)
    target = tmp_path / "copy"
    verify_and_restore(ref, target)
    output = tmp_path / "delta.json"
    restored = settings.model_copy(
        update={"database_url": "sqlite:///" + str(target / "database.sqlite")}
    )
    with pytest.raises(ValueError, match="隔离"):
        export_deletions(restored, ref, output)
    with client.app.state.session_factory.begin() as db:
        db.get(LearningRecord, (1, "only")).revision = 0
    with pytest.raises(ValueError, match="落后"):
        export_deletions(settings, ref, output)
    assert not output.exists()
