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


def test_single_choice_requires_sealed_answer_and_explicit_key(client):
    me, other, _ = pair(client)
    assert client.post(API, headers=me, json=START).is_success
    text = "【第3题】\r\n b \r\n【第7题】\r\n推导过程"
    row = client.post(PATH, headers=me, json=CMD | {"action": "submit", "answer": text}).json()[
        "data"
    ]
    body = marks(row)
    choice = dict(number=3, possible=125, earned=125, rule="single_exact_v1", key="B")
    manual = body["items"][1] | {"earned": 25}
    body.update(rule="mixed_v1", items=[choice, manual])

    def save(item, **updates):
        return client.post(SCORES, headers=me, json=body | {"items": [item, manual]} | updates)

    assert client.post(SCORES, headers=other, json=body).status_code == 404
    for invalid in (
        {"key": "A"},
        {"key": "AB"},
        {"key": ""},
        {"key": "Ｂ"},
        {"earned": 0},
        {"rule": "official"},
        {"answer": "B"},
        {"key": None},
    ):
        assert save(choice | invalid).status_code == 400
    assert save(choice, rule="manual_v1").status_code == 400
    assert (
        save(choice, items=[choice, manual | {"rule": "single_exact_v1", "key": "B"}]).status_code
        == 400
    )
    assert save(choice, confirmed=False).status_code == 400
    first = save(choice)
    assert first.is_success
    receipt = first.json()["data"]
    assert receipt["earned"] == 150 and receipt["possible"] == 225
    assert receipt["items"][0] == choice | {"answer": "B"}
    assert receipt["items"][1] == manual and receipt["source"] == "self"
    assert save(choice).json()["data"] == receipt
    wrong = choice | {"key": "A", "earned": 0}
    assert save(wrong).status_code == 409
    assert save(wrong, command_id=uuid4().hex).status_code == 409
    second = save(wrong, command_id=uuid4().hex, previous_version=1).json()["data"]
    assert second["earned"] == 25
    assert client.get(SCORES, headers=me).json()["data"] == [second, receipt]
    assert client.get(API + "/latest", headers=me).json()["data"]["answer"] == row["answer"]
    assert client.get("/api/v1/v3/paper-scores", headers=me).json()["data"] == []
    assert client.post(API, headers=me, json=START | {"attempt_id": uuid4().hex}).is_success
    assert client.get(SCORES, headers=me).status_code == 409
    assert save(choice).status_code == 409


def test_score_history_pages_stay_bound_to_sealed_exam(client):
    me, other, _ = pair(client)
    assert client.post(API, headers=me, json=START).is_success
    sealed = client.post(PATH, headers=me, json=CMD | {"action": "submit", "answer": TEXT})
    row = sealed.json()["data"]

    def save(previous):
        body = marks(row)
        body["previous_version"] = previous
        body["items"][0]["earned"] = previous
        return client.post(SCORES, headers=me, json=body).json()["data"]

    records = [save(i) for i in range(22)]
    recent = client.get(SCORES, headers=me).json()["data"]
    assert recent == records[:1:-1]
    cursor = {"before_version": recent[-1]["version"]}
    # 翻页之间另一设备已新增一版。仍按上一页末尾读，无遗漏或重复。
    save(22)
    older = client.get(SCORES, headers=me, params=cursor)
    assert older.headers["cache-control"] == "no-store"
    assert older.json()["data"] == records[1::-1]
    assert client.get(SCORES, headers=me, params={"before_version": 1}).json()["data"] == []
    assert client.get(SCORES, headers=me, params={"before_version": 0}).status_code == 400
    assert client.get(SCORES, headers=other, params=cursor).status_code == 404
    assert client.get(API + "/latest", headers=me).json()["data"]["answer"] == TEXT
    assert client.get("/api/v1/v3/paper-scores", headers=me).json()["data"] == []
    assert client.post(API, headers=me, json=START | {"attempt_id": uuid4().hex}).is_success
    assert client.get(SCORES, headers=me, params=cursor).status_code == 409


def test_personal_scoring_basis_retains_versions_and_legacy_retry(client):
    import json

    from app.infra.services.transient import digest
    from app.models.session import StrictExamScore

    me, other, _ = pair(client)
    assert client.post(API, headers=me, json=START).is_success
    text = TEXT.replace("解答甲", "B")
    sealed = client.post(PATH, headers=me, json=CMD | {"action": "submit", "answer": text})
    body = marks(sealed.json()["data"])
    choice, manual = body["items"]
    choice.update(rule="single_exact_v1", key="B", earned=300)
    body.update(rule="mixed_v1")
    # 首版沿用旧端字段及旧顺序，防止升级后对未填依据的重试误报命令冲突。
    legacy = client.post(SCORES, headers=me, json=body).json()["data"]
    ordered = {
        k: body[k]
        for k in (
            "command_id",
            "revision",
            "sealed_at",
            "previous_version",
            "rule",
            "confirmed",
            "items",
        )
    }
    original = json.dumps(ordered, separators=(",", ":"))
    with client.app.state.session_factory() as db:
        saved = db.query(StrictExamScore).filter_by(command_id=body["command_id"]).one()
        assert saved.signature == digest(START["attempt_id"] + ":" + original)
    assert "basis" not in legacy["items"][0] and "basis" not in legacy["items"][1]

    second = body | {"previous_version": 1, "command_id": uuid4().hex}
    items = [choice | {"basis": "复习册第 42 页"}, manual | {"basis": "缺少公式推导，暂记零分"}]
    second["items"] = items
    for invalid in (False, "   ", "第一行\n第二行", "甲" * 241, "甲\x00乙", "甲\u2028乙", "\ufeff"):
        bad = [items[0], manual | {"basis": invalid}]
        assert client.post(SCORES, headers=me, json=second | {"items": bad}).status_code == 400
    response = client.post(SCORES, headers=me, json=second)
    assert response.is_success and response.headers["cache-control"] == "no-store"
    receipt = response.json()["data"]
    assert receipt["source"] == "self" and receipt["earned"] == legacy["earned"]
    assert receipt["items"] == [items[0] | {"answer": "B"}, items[1]]
    assert client.post(SCORES, headers=me, json=second).json()["data"] == receipt
    changed = second | {"items": [items[0] | {"basis": "订正后第 43 页"}, manual]}
    assert client.post(SCORES, headers=me, json=changed).status_code == 409
    changed.update(previous_version=2, command_id=uuid4().hex)
    latest = client.post(SCORES, headers=me, json=changed).json()["data"]
    assert latest["items"][0]["basis"] == "订正后第 43 页"
    assert "basis" not in latest["items"][1]
    assert client.post(SCORES, headers=me, json=body).json()["data"] == legacy
    assert client.get(SCORES, headers=me).json()["data"] == [latest, receipt, legacy]
    assert client.get(SCORES, headers=other).status_code == 404
    assert client.get(API + "/latest", headers=me).json()["data"]["answer"] == text
    assert client.get("/api/v1/v3/paper-scores", headers=me).json()["data"] == []


def test_personal_scoring_basis_size_per_version(client):
    me, _, _ = pair(client)
    assert client.post(API, headers=me, json=START).is_success
    text = "".join(f"【第{i}题】\n答\n" for i in range(1, 43))
    sealed = client.post(PATH, headers=me, json=CMD | {"action": "submit", "answer": text})
    body = marks(sealed.json()["data"])
    body["items"] = [
        dict(number=i, earned=100, possible=100, basis="据" * 240) for i in range(1, 43)
    ]
    body["items"][-1]["basis"] = "据" * 161
    assert client.post(SCORES, headers=me, json=body).status_code == 400
    assert client.get(SCORES, headers=me).json()["data"] == []
    body["items"][-1]["basis"] = "据" * 160
    assert client.post(SCORES, headers=me, json=body).json()["data"]["items"] == body["items"]


def test_competing_choice_keys_and_late_receipt(client):
    """同一人两次登录，同时确认不同的答案键。重放原命令只能取得原版。"""
    from app.tests.test_sync import headers

    first, second = headers(client), headers(client)
    assert first != second
    assert client.post(API, headers=first, json=START).is_success
    answer = TEXT.replace("解答甲", "B")
    sealed = client.post(PATH, headers=first, json=CMD | {"action": "submit", "answer": answer})
    row = sealed.json()["data"]

    def submit(actor, data):
        return client.post(SCORES, headers=actor, json=data)

    requests = []
    for actor, key in ((first, "B"), (second, "C")):
        body = marks(row)
        body["rule"] = "mixed_v1"
        body["items"][0].update(
            rule="single_exact_v1",
            key=key,
            earned=300 if key == "B" else 0,
            basis=f"本人核对 {key}",
        )
        requests.append((actor, body))

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda args: submit(*args), requests))
    assert sorted(r.status_code for r in results) == [200, 409]
    index = next(i for i, r in enumerate(results) if r.is_success)
    winner = results[index].json()["data"]
    assert winner["version"] == 1
    other, changes = requests[1 - index]
    assert client.get(SCORES, headers=other).json()["data"] == [winner]
    revised = submit(other, changes | {"command_id": uuid4().hex, "previous_version": 1})
    latest = revised.json()["data"]
    assert latest["version"] == 2
    assert latest["items"][0] == changes["items"][0] | {"answer": "B"}
    assert winner["earned"] != latest["earned"]
    assert submit(*requests[index]).json()["data"] == winner
    for actor in (first, second):
        assert client.get(SCORES, headers=actor).json()["data"] == [latest, winner]
        assert client.get(API + "/latest", headers=actor).json()["data"]["answer"] == answer
