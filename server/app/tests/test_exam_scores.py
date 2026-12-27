"""EXM-D03 合成纸笔答卷，确认分项自评，保留封卷及打分历史。"""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from app.tests.test_room_grants import pair
from app.tests.test_strict_exam import API, CMD, START

PATH = API + "/" + START["attempt_id"]
SCORES = PATH + "/scores"
TEXT = "草稿说明\n【第3题】\n解答甲\n【第7题】\n解答乙"


def marks(row):
    return {
        "command_id": uuid4().hex,
        "confirmed": True,
        "revision": row["revision"],
        "sealed_at": row["sealed_at"],
        "previous_version": 0,
        "rule": "manual_v1",
        "items": [
            {"number": 3, "earned": 250, "possible": 300},
            {"number": 7, "earned": 0, "possible": 100},
        ],
    }


def test_self_score_bound_to_sealed_exam(client):
    me, other, _ = pair(client)
    assert client.post(API, headers=me, json=START).is_success
    assert client.get(SCORES, headers=me).status_code == 409
    assert client.get(SCORES, headers=other).status_code == 404
    answer = {**CMD, "action": "submit", "answer": TEXT}
    sealed = client.post(PATH, headers=me, json=answer).json()["data"]
    body = marks(sealed)

    def save(actor=me, **updates):
        return client.post(SCORES, headers=actor, json=body | updates)

    assert save(actor=other).status_code == 404
    assert save(confirmed=False).status_code == 400
    assert save(sealed_at=sealed["sealed_at"] - 1).status_code == 409
    assert save(revision=1).status_code == 409
    assert save(rule="official").status_code == 400
    a, b = body["items"]
    for items in (
        [a],
        [a, a],
        [a, b | {"number": 8}],
        [a | {"earned": 301}, b],
        [a | {"earned": False}, b],
        [a, b | {"possible": 0}],
    ):
        assert save(items=items).status_code == 400
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: save(), range(2)))
    assert all(r.is_success for r in results)
    initial = results[0].json()["data"]
    assert results[1].json()["data"] == initial
    assert initial["earned"] == 250 and initial["possible"] == 400
    assert initial["version"] == 1 and initial["items"] == body["items"]
    assert initial["rule"] == "manual_v1" and initial["source"] == "self"
    assert save(command_id=uuid4().hex).status_code == 409
    assert save(previous_version=1).status_code == 409
    newer = save(previous_version=1, command_id=uuid4().hex, items=[a, b | {"earned": 100}])
    assert newer.json()["data"]["version"] == 2
    assert save().json()["data"] == initial
    history = client.get(SCORES, headers=me)
    assert history.headers["cache-control"] == "no-store"
    assert history.json()["data"] == [newer.json()["data"], initial]
    assert client.get(API + "/latest", headers=me).json()["data"]["answer"] == TEXT
    assert client.get("/api/v1/v3/paper-scores", headers=me).json()["data"] == []
    assert client.post(API, headers=me, json=START | {"attempt_id": uuid4().hex}).is_success
    assert client.get(SCORES, headers=me).status_code == 409
    assert save().status_code == 409


def test_self_score_rejects_ambiguous_or_empty_sections(client):
    me, _, _ = pair(client)
    for text in ("无题号", TEXT.replace("7", "3"), TEXT.replace("解答甲", " ")):
        start = START | {"attempt_id": uuid4().hex}
        path = API + "/" + start["attempt_id"]
        assert client.post(API, headers=me, json=start).is_success
        sealed = client.post(path, headers=me, json=CMD | {"action": "submit", "answer": text})
        res = client.post(path + "/scores", headers=me, json=marks(sealed.json()["data"]))
        assert res.status_code == 400
