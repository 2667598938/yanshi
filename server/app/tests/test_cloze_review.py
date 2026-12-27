"""CLZ-D01。版本、逐空证据、同一正式实例只结算一次。"""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from app.modules.study.services import repetition
from app.tests.test_room_grants import pair

BASE = "/api/v1/v3/cloze-cards"
SOURCE = {"source": "若甲则乙", "blanks": [{"start": 1, "end": 2}, {"start": 3, "end": 4}]}


def setup_card(client, body=SOURCE):
    h, other, _ = pair(client)
    path = BASE + ("/blanks" if "blanks" in body else "")
    card = client.post(path, headers=h, json=body).json()["data"]
    url = f"{BASE}/{card['id']}/practice"
    response = client.get(url, headers=h)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["version"] == card["version"] and data["schedule"] is None
    stamp = {"created_at": card["created_at"], "version": card["version"]}
    answers = [
        dict(id=part["id"], answer=part["answer"], grade="remembered", aid="none")
        for part in data["parts"]
    ]
    return (
        h,
        other,
        url,
        stamp,
        dict(**stamp, command_id=uuid4().hex, parts=answers, mode="practice"),
    )


def test_cloze_review_formal_and_free(client, monkeypatch):
    now = 1780000000000
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    h, other, url, stamp, body = setup_card(client)
    assert [p["answer"] for p in body["parts"]] == ["甲", "乙"]
    assert client.get(url, headers=other).status_code == 404
    join = stamp | {"rule": "all_independent", "confirmed": True}
    assert client.post(url + "/enroll", headers=h, json=stamp).status_code == 400
    first = client.post(url + "/enroll", headers=h, json=join).json()["data"]
    assert first["due_at"] == now + repetition.INTERVALS[0] * 60000
    assert client.post(url + "/enroll", headers=h, json=join).json()["data"] == first
    formal = body | {
        "mode": "scheduled",
        "occurrence": first["occurrence"],
        "command_id": uuid4().hex,
    }
    assert client.post(url, headers=h, json=formal).status_code == 409
    now = first["due_at"]
    body["parts"][1]["aid"] = "revealed"
    free = client.post(url, headers=h, json=body).json()["data"]
    assert free["mode"] == "practice" and free["independent"] == 1 and free["schedule"] == first
    assert client.post(url, headers=other, json=body).status_code == 404
    assert client.post(url, headers=h, json=body).json()["data"] == free
    assert client.post(url, headers=h, json=body | {"parts": body["parts"][:1]}).status_code == 409
    result = client.post(url, headers=h, json=formal).json()["data"]
    assert result["schedule"]["stage"] == 0 and not result["advanced"]
    assert result["schedule"]["occurrence"] != first["occurrence"]
    assert client.post(url, headers=h, json=formal).json()["data"] == result
    assert client.post(url, headers=h, json=formal | {"command_id": uuid4().hex}).status_code == 409
    now = result["schedule"]["due_at"]
    formal["parts"][1]["aid"] = "none"
    formal["occurrence"] = result["schedule"]["occurrence"]

    def attempt(_):
        return client.post(url, headers=h, json=formal | {"command_id": uuid4().hex})

    with ThreadPoolExecutor(2) as pool:
        outputs = list(pool.map(attempt, range(2)))
    assert sorted(r.status_code for r in outputs) == [200, 409]
    current = client.get(url, headers=h).json()["data"]
    assert current["schedule"]["stage"] == 1
    assert current["schedule"]["due_at"] == now + repetition.INTERVALS[1] * 60000
    assert current["last"]["advanced"] and current["last"]["independent"] == 2


def test_cloze_attempt_validation_and_old_version(client):
    h, _, url, _stamp, body = setup_card(client)
    a, b = body["parts"]
    for invalid in (
        [],
        [a],
        [a, a],
        [a, b | {"id": "missing"}],
        [a, b | {"answer": ""}],
        [a, b | {"aid": "unknown"}],
    ):
        assert client.post(url, headers=h, json=body | {"parts": invalid}).status_code == 400
    assert client.get(url, headers=h).json()["data"]["last"] is None
    body["parts"] = [a | {"aid": "hint"}, b | {"answer": "", "grade": "skipped"}]
    first = client.post(url, headers=h, json=body).json()["data"]
    assert first["independent"] == 0 and first["parts"] == body["parts"]
    assert client.put(
        url.removesuffix("practice") + "blanks", headers=h, json=SOURCE | {"expected": 1}
    ).is_success
    assert client.post(url, headers=h, json=body).json()["data"] == first
    assert client.post(url, headers=h, json=body | {"command_id": uuid4().hex}).status_code == 409
    assert client.get(url, headers=h).json()["data"]["last"] is None
    assert client.delete(url.removesuffix("/practice"), headers=h).is_success
    assert client.post(url, headers=h, json=body).status_code == 404
    with client.app.state.session_factory() as db:
        from app.models.v3 import ClozeAttempt

        assert db.query(ClozeAttempt).count() == 0


def test_cloze_legacy_question_self_report_only(client):
    h, _, url, _stamp, body = setup_card(client, {"front": "说出定义", "answer": "连续性"})
    assert len(body["parts"]) == 1
    body["parts"][0].update(answer="用自己的话复述", grade="again")
    result = client.post(url, headers=h, json=body).json()["data"]
    assert result["parts"] == body["parts"] and not result["advanced"]
    assert (
        client.post(
            url, headers=h, json=body | {"created_at": "old", "command_id": uuid4().hex}
        ).status_code
        == 409
    )
