"""末次快照之后的撤权和物理删除只在待还原副本生效。"""

import json
import sqlite3
from contextlib import closing

import pytest

from app.infra.services.backup import create_backup, export_deletions, verify_and_restore
from app.models import User
from app.models.account import RegistrationProof, UserAuth
from app.models.v3 import (
    ClozeCard,
    ClozeVersion,
    Highlight,
    PaperScore,
    Passage,
    PassageMark,
    QuickTaskSlot,
)
from app.tests.test_identity_consent import REGISTER, pending
from app.tests.test_room_grants import pair


def recover(settings, old, ref, tmp_path):
    evidence = tmp_path / "deletions.json"
    digest = export_deletions(settings, ref, evidence)
    target = tmp_path / "check"
    verify_and_restore(
        old, target, privacy_reference=ref, deletions=evidence, deletions_sha256=digest
    )
    return sqlite3.connect(target / "database.sqlite")


def test_removed_private_objects_do_not_reappear(client, tmp_path):
    pair(client)
    settings = client.app.state.settings
    factory = client.app.state.session_factory
    with factory.begin() as db:
        peer = db.query(User).filter(User.id != 1).first().id
        for uid in (1, peer):
            db.add(
                Passage(user_id=uid, key="shared", version=1, title="私人文字", content="不可恢复")
            )
            db.add(Passage(user_id=uid, key="kept", version=1, title="另一段", content="保留原文"))
            db.flush()
            db.add(
                PassageMark(
                    user_id=uid, key="kept", version=1, id="mark", payload='{"note":"私人批注"}'
                )
            )
            db.add(ClozeCard(id=uid, user_id=uid, front="题面", answer="私人答案"))
            db.flush()
            db.add(ClozeVersion(card_id=uid, version=1, payload="{}"))
            db.add(Highlight(user_id=uid, date="2026-12-27", text="私密高光"))
            db.add(PaperScore(user_id=uid, year=2026, subject="语文", score=120))
            db.add(QuickTaskSlot(user_id=uid, title="复盘"))
    old = create_backup(settings, tmp_path)
    ref = create_backup(settings, tmp_path)
    with factory.begin() as db:
        db.delete(db.get(Passage, (1, "shared", 1)))
        for model in (PassageMark, ClozeCard, Highlight, PaperScore, QuickTaskSlot):
            db.query(model).filter_by(user_id=1).delete()
        db.flush()
        # 相同主键的新卡不能证明原卡仍在。
        db.add(ClozeCard(id=1, user_id=1, front="另一题", answer="另一个答案"))
    with closing(recover(settings, old, ref, tmp_path)) as db:
        assert db.execute("SELECT user_id FROM study_passages WHERE key='shared'").fetchall() == [
            (peer,)
        ]
        assert db.execute("SELECT count(*) FROM study_passages WHERE key='kept'").fetchone() == (2,)
        for table in (
            "study_passage_marks",
            "v3_cloze_cards",
            "v3_highlights",
            "v3_paper_scores",
            "v3_quick_task_slots",
        ):
            assert db.execute(f"SELECT user_id FROM {table}").fetchall() == [(peer,)]
        assert db.execute("SELECT card_id FROM v3_cloze_versions").fetchall() == [(peer,)]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    data = (tmp_path / "deletions.json").read_text()
    assert not any(text in data for text in ("私人", "语文", "私密", "题面", "不可恢复"))
    with factory() as db:
        assert db.get(ClozeCard, 1).answer == "另一个答案"


def test_registration_revoked_after_last_reference(client, tmp_path):
    uid = client.post(REGISTER, json=pending(client)).json()["data"]["user_id"]
    settings = client.app.state.settings
    factory = client.app.state.session_factory
    with factory.begin() as db:
        db.add(UserAuth(user_id=1, provider="wechat", provider_uid="synthetic-detached"))
    old = create_backup(settings, tmp_path)
    ref = create_backup(settings, tmp_path)
    with factory.begin() as db:
        db.query(RegistrationProof).filter_by(user_id=uid).delete()
        db.query(UserAuth).filter_by(user_id=1).delete()
    with closing(recover(settings, old, ref, tmp_path)) as db:
        assert db.execute("SELECT status FROM users WHERE id=?", (uid,)).fetchone() == ("banned",)
        assert not db.execute(
            "SELECT 1 FROM registration_proofs WHERE user_id=?", (uid,)
        ).fetchone()
        assert not db.execute("SELECT 1 FROM user_auth WHERE user_id=1").fetchone()
    raw = (tmp_path / "deletions.json").read_text()
    assert "synthetic-detached" not in raw and "@" not in raw
    with factory() as db:
        assert db.get(User, uid).status == "active"


def test_new_authority_needs_fresh_reference(client, tmp_path):
    from app.modules.account.services.privileged_policy import activate

    state = client.app.state
    settings = state.settings
    ref = create_backup(settings, tmp_path)
    settings.privileged_policy_revision = 2
    activate(state)
    output = tmp_path / "new.json"
    with pytest.raises(ValueError, match="高权限"):
        export_deletions(settings, ref, output)
    assert not output.exists()
    newer = create_backup(settings, tmp_path)
    export_deletions(settings, newer, output)
    assert "fingerprint" not in json.loads(output.read_bytes())


def test_reject_malformed_withdrawals_and_label_legacy(client, tmp_path):
    from copy import deepcopy
    from hashlib import sha256

    settings = client.app.state.settings
    factory = client.app.state.session_factory
    with factory.begin() as db:
        db.add(QuickTaskSlot(user_id=1, title="旧入口"))
    old = create_backup(settings, tmp_path)
    ref = create_backup(settings, tmp_path)
    with factory.begin() as db:
        db.query(QuickTaskSlot).delete()
        db.get(User, 1).token_version += 1
    evidence = tmp_path / "evidence.json"
    export_deletions(settings, ref, evidence)
    valid = json.loads(evidence.read_bytes())
    assert valid["format"] == 2 and valid["withdrawals"]["disabled"] == [[1]]
    target = tmp_path / "isolated"

    def restore(data):
        path = tmp_path / "input.json"
        path.write_text(json.dumps(data))
        return verify_and_restore(
            old,
            target,
            privacy_reference=ref,
            deletions=path,
            deletions_sha256=sha256(path.read_bytes()).hexdigest(),
        )

    for variant in ("extra", "missing", "owner", "epoch", "repeat", "type"):
        payload = deepcopy(valid)
        items = payload["withdrawals"]["missing"]
        row = items["v3_quick_task_slots"][0]
        if variant == "extra":
            items["users"] = []
        elif variant == "missing":
            del items["v3_quick_task_slots"]
        elif variant == "owner":
            row[0] = 2
        elif variant == "epoch":
            row[2] = "1990-01-01 00:00:00"
        elif variant == "repeat":
            items["v3_quick_task_slots"].append(row)
        else:
            payload["withdrawals"]["disabled"] = [[True]]
        with pytest.raises(ValueError, match="删除清单"):
            restore(payload)
        assert not target.exists()
    assert restore(valid)["privacy"]["deletions_format"] == 2
    with closing(sqlite3.connect(target / "database.sqlite")) as db:
        assert db.execute("SELECT status FROM users WHERE id=1").fetchone() == ("banned",)
    target = tmp_path / "legacy"
    del valid["withdrawals"]
    valid["format"] = 1
    assert restore(valid)["privacy"]["deletions_format"] == 1


@pytest.mark.parametrize("via_manifest", [False, True])
def test_invalidated_confirmation_window_is_not_restored(client, tmp_path, via_manifest):
    uid = client.post(REGISTER, json=pending(client)).json()["data"]["user_id"]
    settings = client.app.state.settings
    old = create_backup(settings, tmp_path)
    ref = create_backup(settings, tmp_path)
    with client.app.state.session_factory.begin() as db:
        proof = db.query(RegistrationProof).filter_by(user_id=uid).one()
        proof.expires_at = proof.confirmed_at
    if via_manifest:
        restored = recover(settings, old, ref, tmp_path)
    else:
        target = tmp_path / "changed"
        verify_and_restore(old, target, privacy_reference=create_backup(settings, tmp_path))
        restored = sqlite3.connect(target / "database.sqlite")
    with closing(restored) as db:
        assert db.execute("SELECT status FROM users WHERE id=?", (uid,)).fetchone() == ("banned",)
        assert not db.execute(
            "SELECT 1 FROM registration_proofs WHERE user_id=?", (uid,)
        ).fetchone()
