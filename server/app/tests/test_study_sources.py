"""MAT-D02 与 CLZ-D01。本人纯文字资料、码点选区和多空卡。"""

from app.tests.test_room_grants import pair
from app.tests.test_sync import op_id, send, task

ROOT = "/api/v1/v3"
SOURCE = "📖极限存在，当且仅当左右极限相等。"


def test_versioned_passage_marks(client):
    me, other, _ = pair(client)
    api = ROOT + "/passages"
    payload = {"title": "高数笔记", "text": SOURCE}
    first = client.post(api, headers=me, json=payload)
    assert first.status_code == 200
    key = first.json()["data"]["key"]
    url = api + "/" + key
    assert client.get(api, headers=other).json()["data"] == []
    assert client.get(url + "/1", headers=other).status_code == 404
    mark = {"start": 1, "end": 3, "quote": "极限", "note": "定义", "kind": "note"}
    marks = url + "/1/marks"
    assert client.post(marks, headers=other, json=mark).status_code == 404
    for bad in [{"start": 0}, {"start": 3}, {"end": 500}, {"quote": "函数"}, {"kind": "unknown"}]:
        assert client.post(marks, headers=me, json={**mark, **bad}).status_code == 400
    assert client.post(marks, headers=me, json=mark).is_success
    assert client.post(marks, headers=me, json={**mark, "kind": "bookmark", "note": ""}).is_success
    change = [{"id": "read", "record": task("read"), "expectedRevision": 0}]
    assert send(client, other, op_id(), change).is_success
    assert client.get(api + "/targets", headers=me).json()["data"] == []
    link = {**mark, "target": "read", "kind": "link"}
    assert client.post(marks, headers=me, json=link).status_code == 404
    assert send(client, me, op_id(), change).is_success
    assert client.get(api + "/targets", headers=me).json()["data"] == [
        {"id": "read", "type": "task", "label": "做极限"}
    ]
    linked = client.post(marks, headers=me, json=link).json()["data"]
    assert client.delete(marks + "/" + linked["id"], headers=other).status_code == 404
    assert client.delete(marks + "/" + linked["id"], headers=me).is_success
    assert send(client, me, op_id(), [{**change[0], "expectedRevision": 1}]).is_success
    new = {**payload, "text": "前言" + SOURCE, "expected": 1}
    assert client.post(url, headers=me, json=new).json()["data"]["version"] == 2
    assert client.post(url, headers=me, json=new).status_code == 409
    assert client.get(url + "/2", headers=me).json()["data"]["marks"] == []
    old = client.get(url + "/1", headers=me).json()["data"]
    assert old["text"] == SOURCE and len(old["marks"]) == 2 and old["latest"] == 2
    assert client.delete(url, headers=me, params={"expected": 1}).status_code == 409
    assert client.delete(url, headers=me, params={"expected": 2}).is_success
    assert client.get(url + "/1", headers=me).status_code == 404


def test_cloze_blanks_and_legacy_versions(client):
    me, other, _ = pair(client)
    api = ROOT + "/cloze-cards"
    body = {"source": SOURCE, "blanks": [{"start": 1, "end": 3}, {"start": 3, "end": 5}]}
    created = client.post(api + "/blanks", headers=me, json=body)
    assert created.status_code == 200
    card = created.json()["data"]
    path = api + "/" + str(card["id"])
    assert card["version"] == 1 and card["answer"] == "极限 / 存在"
    assert "存在" not in card["front"]
    for spans in [
        [],
        [{"start": 0, "end": 1000}],
        [{"start": 3, "end": 3}],
        body["blanks"] * 2,
        [{"start": 1, "end": 4}, {"start": 3, "end": 5}],
    ]:
        assert (
            client.post(api + "/blanks", headers=me, json={**body, "blanks": spans}).status_code
            == 400
        )
    prior = client.get(path + "/versions/1", headers=me).json()["data"]
    assert prior["source"] == SOURCE
    assert len({v["id"] for v in prior["blanks"]}) == 2
    assert client.get(path + "/versions/1", headers=other).status_code == 404
    edit = {**body, "source": SOURCE + "复查", "expected": 1}
    assert client.put(path + "/blanks", headers=other, json=edit).status_code == 404
    assert client.put(path + "/blanks", headers=me, json=edit).json()["data"]["version"] == 2
    assert client.put(path + "/blanks", headers=me, json=edit).status_code == 409
    assert client.get(path + "/versions/1", headers=me).json()["data"] == prior
    assert client.get(path + "/versions/2", headers=me).json()["data"]["blanks"] == prior["blanks"]
    legacy = {"front": "首都", "answer": "北京"}
    assert client.put(path, headers=me, json=legacy).status_code == 409
    assert client.delete(path, headers=me).is_success
    assert client.get(path + "/versions/1", headers=me).status_code == 404
    row = client.post(api, headers=me, json=legacy).json()["data"]
    old = api + "/" + str(row["id"])
    assert client.put(old, headers=me, json={**legacy, "front": "中国首都"}).is_success
    assert client.get(old + "/versions/1", headers=me).json()["data"]["front"] == "首都"
    assert client.get(old + "/versions/2", headers=me).json()["data"]["front"] == "中国首都"


def test_copy_verified_mark_to_latest_only(client):
    me, other, _ = pair(client)
    api = ROOT + "/passages"
    body = {"title": "笔记", "text": SOURCE}
    key = client.post(api, headers=me, json=body).json()["data"]["key"]
    url = api + "/" + key
    marks = url + "/1/marks"
    note = dict(start=1, end=5, quote="极限存在", note="查验", kind="note")
    mid = client.post(marks, headers=me, json=note).json()["data"]["id"]
    ambiguous = client.post(marks, headers=me, json={**note, "quote": "极限", "end": 3}).json()[
        "data"
    ]["id"]
    assert client.post(
        url, headers=me, json={**body, "expected": 1, "text": "前言" + SOURCE}
    ).is_success
    data = dict(target_version=2, start=3, confirmed=True)
    path = marks + "/" + mid + "/copy"
    assert client.post(path, headers=other, json=data).status_code == 404
    for patch in ({"confirmed": False}, {"start": 4}, {"target_version": 1}):
        assert client.post(path, headers=me, json={**data, **patch}).status_code == 409
    assert client.post(marks + "/" + ambiguous + "/copy", headers=me, json=data).status_code == 409
    r = client.post(path, headers=me, json=data)
    assert r.is_success
    assert client.post(path, headers=me, json=data).json() == r.json()
    assert client.get(url + "/2", headers=me).json()["data"]["marks"] == [
        {**note, "id": r.json()["data"]["id"], "start": 3, "end": 7, "target": None}
    ]
    assert len(client.get(url + "/1", headers=me).json()["data"]["marks"]) == 2
    assert client.post(url, headers=me, json={**body, "expected": 2}).is_success
    assert client.post(path, headers=me, json=data).status_code == 409
    assert client.delete(marks + "/" + mid, headers=me).is_success
    assert (
        client.post(path, headers=me, json={**data, "target_version": 3, "start": 1}).status_code
        == 404
    )


def test_ambiguous_copy_requires_explicit_current_selection(client):
    me, other, _ = pair(client)
    api = ROOT + "/passages"
    original = {"title": "极限", "text": "📚极限"}
    key = client.post(api, headers=me, json=original).json()["data"]["key"]
    url = api + "/" + key
    note = dict(start=1, end=3, quote="极限", note="选择后者", kind="note")
    mid = client.post(url + "/1/marks", headers=me, json=note).json()["data"]["id"]
    path = url + "/1/marks/" + mid + "/copy"
    edition = original | {"text": "甲极限📚乙极限", "expected": 1}
    assert client.post(url, headers=me, json=edition).is_success
    copy = dict(confirmed=True, target_version=2, start=5)
    assert client.post(path, headers=me, json=copy).status_code == 409
    selection = dict(start=5, end=7, quote="极限")
    payload = copy | {"selection": selection}
    assert client.post(path, headers=other, json=payload).status_code == 404
    for patch in [{"end": 8}, {"start": 1}, {"quote": "乙极"}]:
        wrong = copy | {"selection": selection | patch}
        assert client.post(path, headers=me, json=wrong).status_code == 409
    result = client.post(path, headers=me, json=payload)
    assert result.is_success and client.post(path, headers=me, json=payload).json() == result.json()
    (mark,) = client.get(url + "/2", headers=me).json()["data"]["marks"]
    assert mark["start"] == 5 and mark["end"] == 7 and mark["note"] == note["note"]
    assert client.post(url, headers=me, json=edition | {"expected": 2}).is_success
    assert client.post(path, headers=me, json=payload).status_code == 409
