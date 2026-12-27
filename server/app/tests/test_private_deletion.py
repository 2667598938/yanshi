"""学习删除后，旧命令回放不得送回正文。旧库独立校验。"""

import json
import sqlite3
from contextlib import closing

from app.infra.services.backup import create_backup, verify_and_restore
from app.models import LearningOperation
from app.tests.test_room_grants import pair
from app.tests.test_sync import op_id, send, task


def test_deleted_receipt_does_not_resurrect_body(client):
    first, other, _ = pair(client)
    command = op_id()
    payload = [
        {"id": key, "record": task(key, title), "expectedRevision": 0}
        for key, title in [('same_%"', "仅此记录撤回"), ("keep", "其他条目不变")]
    ]
    for who in (first, other):
        assert send(client, who, command, payload).is_success
    original = send(client, first, command, payload).json()["data"]["changed"]
    key = payload[0]["id"]
    assert send(
        client, first, op_id(), [{"id": key, "expectedRevision": 1, "record": None}]
    ).is_success
    expected = [{"id": key, "revision": 2, "record": None}, original[1]]
    assert send(client, first, command, payload).json()["data"]["changed"] == expected
    assert send(client, other, command, payload).json()["data"]["changed"] == original
    assert send(client, first, command, payload[1:]).status_code == 409
    assert send(
        client,
        first,
        op_id(),
        [{**payload[0], "expectedRevision": 2, "record": task(key, "新条目")}],
    ).is_success
    with client.app.state.session_factory() as db:
        assert json.loads(db.get(LearningOperation, (1, command)).result)["changed"] == expected
    assert send(client, first, command, payload).json()["data"]["changed"] == expected


def test_restore_excludes_removed_study_rows_and_old_receipts(client, tmp_path):
    settings = client.app.state.settings
    first, other, _ = pair(client)

    def make_card(who, front):
        res = client.post(
            "/api/v1/v3/cloze-cards", headers=who, json={"front": front, "answer": "测试答案"}
        )
        return res.json()["data"]["id"]

    keep = make_card(other, "另一账号")
    old = make_card(first, "已删除的私有卡")
    key = op_id()
    payload = [{"id": "gone", "record": task("gone", "历史残留正文"), "expectedRevision": 0}]
    result = send(client, first, key, payload).json()["data"]
    assert send(
        client, first, op_id(), [{"id": "gone", "expectedRevision": 1, "record": None}]
    ).is_success
    with client.app.state.session_factory.begin() as db:
        db.get(LearningOperation, (1, key)).result = json.dumps(result, ensure_ascii=False)
    snapshot = create_backup(settings, tmp_path)
    assert client.delete(f"/api/v1/v3/cloze-cards/{old}", headers=first).is_success
    make_card(first, "新卡，可能复用主键")
    current = create_backup(settings, tmp_path)
    target = tmp_path / "protected"
    verify_and_restore(snapshot, target, privacy_reference=current)
    with closing(sqlite3.connect(target / "database.sqlite")) as db:
        assert db.execute("SELECT id,front FROM v3_cloze_cards").fetchall() == [(keep, "另一账号")]
        assert not db.execute(
            "SELECT 1 FROM learning_operations WHERE result LIKE '%历史残留正文%'"
        ).fetchone()


def test_reference_clears_removed_passages_and_marks(client, tmp_path):
    from app.tests.test_sync import headers

    h = headers(client)
    api = "/api/v1/v3/passages"

    def create(title):
        key = client.post(api, headers=h, json={"title": title, "text": "待清理的标注"}).json()[
            "data"
        ]["key"]
        return api + "/" + key

    keep = create("保留资料")
    gone = create("删除资料")
    marks = keep + "/1/marks"
    mid = client.post(
        marks,
        headers=h,
        json={"kind": "note", "start": 0, "end": 1, "quote": "待", "note": "私有内容"},
    ).json()["data"]["id"]
    settings = client.app.state.settings
    first = create_backup(settings, tmp_path)
    assert client.delete(marks + "/" + mid, headers=h).is_success
    assert client.delete(gone + "?expected=1", headers=h).is_success
    later = create_backup(settings, tmp_path)
    target = tmp_path / "shadow"
    verify_and_restore(first, target, privacy_reference=later)
    with closing(sqlite3.connect(target / "database.sqlite")) as db:
        assert db.execute("SELECT title FROM study_passages").fetchall() == [("保留资料",)]
        assert not db.execute("SELECT 1 FROM study_passage_marks").fetchone()
