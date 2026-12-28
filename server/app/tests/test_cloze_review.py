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


def test_due_aid_survives_refresh_and_free_practice(client, monkeypatch):
    now = 1780000000000
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    h, other, url, stamp, body = setup_card(client)
    joined = client.post(
        url + "/enroll",
        headers=h,
        json=stamp
        | {
            "rule": "all_independent",
            "confirmed": True,
        },
    ).json()["data"]
    now = joined["due_at"]
    first, second = body["parts"]
    assisted = body | {"parts": [first | {"aid": "revealed"}, second]}
    assert client.post(url, headers=h, json=assisted).is_success
    formal = body | {
        "mode": "scheduled",
        "command_id": uuid4().hex,
        "occurrence": joined["occurrence"],
    }
    assert client.post(url, headers=other, json=formal).status_code == 404
    result = client.post(url, headers=h, json=formal).json()["data"]
    assert not result["advanced"] and result["independent"] == 1
    assert result["parts"][0]["aid"] == "revealed"
    assert client.post(url, headers=h, json=formal).json()["data"] == result
    now = result["schedule"]["due_at"]
    new = formal | {"command_id": uuid4().hex, "occurrence": result["schedule"]["occurrence"]}
    assert client.post(url, headers=h, json=new).json()["data"]["advanced"]


def test_due_aid_is_scoped_monotone_and_idempotent(client, monkeypatch):
    now = 1780000000000
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    h, other, url, stamp, body = setup_card(client)
    joined = client.post(
        url + "/enroll",
        headers=h,
        json=stamp
        | {
            "rule": "all_independent",
            "confirmed": True,
        },
    ).json()["data"]
    key = body["parts"][0]["id"]
    mark = stamp | {"occurrence": joined["occurrence"], "id": key, "aid": "hint"}
    assert client.post(url + "/aid", headers=h, json=mark).status_code == 409
    now = joined["due_at"]
    assert client.post(url + "/aid", headers=other, json=mark).status_code == 404
    for patch in [{"occurrence": "f" * 32}, {"version": 2}, {"id": "unknown"}]:
        assert client.post(url + "/aid", headers=h, json=mark | patch).status_code == 409
    for aid in ("hint", "revealed", "hint"):
        assert client.post(url + "/aid", headers=h, json=mark | {"aid": aid}).is_success
    state = client.get(url, headers=h).json()["data"]
    assert state["occurrence_aids"] == {key: "revealed"} and state["last"] is None
    formal = body | {"mode": "scheduled", "occurrence": joined["occurrence"]}
    result = client.post(url, headers=h, json=formal).json()["data"]
    assert not result["advanced"] and result["parts"][0]["aid"] == "revealed"
    assert client.get(url, headers=h).json()["data"]["occurrence_aids"] == {}
    assert client.post(url + "/aid", headers=h, json=mark).status_code == 409


def test_whole_card_reveal_due_version_and_account(client, monkeypatch):
    now = 1780000000000
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    h, other, url, stamp, body = setup_card(client)
    cycle = client.post(
        url + "/enroll",
        headers=h,
        json=stamp | {"confirmed": True, "rule": "all_independent"},
    ).json()["data"]
    item = stamp | {"id": int(url.split("/")[-2])}

    def reveal(*items, actor=h):
        return client.post(BASE + "/reveal", headers=actor, json={"cards": list(items)})

    def evidence():
        return client.get(url, headers=h).json()["data"]["occurrence_aids"]

    assert reveal(item, actor=other).status_code == 404
    assert reveal(item).json()["data"] == {"confirmed": [item["id"]]}
    assert evidence() == {}
    now = cycle["due_at"]
    assert reveal(item, item | {"id": item["id"] + 1}).status_code == 404
    assert reveal(item | {"version": 2}).status_code == 409
    assert reveal(item | {"created_at": "旧卡"}).status_code == 409
    assert reveal(item, item).status_code == 400
    assert reveal(item | {"practice_occurrence": None}).status_code == 409
    assert evidence() == {}
    assert reveal(item).is_success and reveal(item).is_success
    assert evidence() == {p["id"]: "revealed" for p in body["parts"]}
    result = client.post(
        url, headers=h, json=body | {"mode": "scheduled", "occurrence": cycle["occurrence"]}
    ).json()["data"]
    assert result["independent"] == 0 and not result["advanced"]
    assert evidence() == {}


def test_card_policy_selection_keeps_one_versioned_cycle(client, monkeypatch):
    now = 1780000000000
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    h, other, url, stamp, answer = setup_card(client)
    offered = client.get(url, headers=h).json()["data"]["presets"]
    assert offered["fixed"]["minutes"] == list(repetition.INTERVALS)
    graded = offered["graded"]
    assert graded["minutes"] == [1440, 4320, 10080, 20160, 43200]
    policy = {"version": 1, "kind": "custom", "minutes": [2, 9]}

    def join(choice, headers=h):
        selection = stamp | {"rule": "all_independent", "confirmed": True, "policy": choice}
        return client.post(url + "/enroll", headers=headers, json=selection)

    assert join(policy, other).status_code == 404
    for bad in ([], [0], [1, 1], [2, 1], [525601], [1.5], [True], list(range(1, 10))):
        assert join(policy | {"minutes": bad}).status_code == 400
    assert join(graded | {"minutes": [1]}).status_code == 409
    assert join(policy | {"version": 2}).status_code == 409
    assert client.get(url, headers=h).json()["data"]["schedule"] is None
    first = join(policy).json()["data"]
    assert first["policy"] == {**policy, "cycle": 1}
    assert first["due_at"] == now + 120000
    assert join(graded).status_code == 409
    assert join(policy).json()["data"] == first
    now = first["due_at"]
    formal = answer | {"mode": "scheduled", "occurrence": first["occurrence"]}
    receipt = client.post(url, headers=h, json=formal).json()["data"]
    second = receipt["schedule"]
    assert second["due_at"] == now + 540000
    assert second["policy"] == first["policy"]
    assert join(policy).json()["data"] == second
    assert client.post(url, headers=h, json=formal).json()["data"] == receipt
    now = second["due_at"]
    formal.update(occurrence=second["occurrence"], command_id=uuid4().hex)
    last = client.post(url, headers=h, json=formal).json()["data"]
    assert last["schedule"]["complete"] and not last["schedule"]["occurrence"]
    assert join(policy).json()["data"] == last["schedule"]
    assert client.put(
        url.removesuffix("practice") + "blanks", headers=h, json=SOURCE | {"expected": 1}
    ).is_success
    assert join(graded).status_code == 409
    stamp["version"] = 2
    assert join(graded).json()["data"]["due_at"] == now + 86400000
    assert client.post(url, headers=h, json=formal).json()["data"] == last


def test_card_pause_resume_defer_keeps_occurrence_and_aids(client, monkeypatch):
    now = 1780000000000
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    h, other, url, stamp, body = setup_card(client)
    first = client.post(
        url + "/enroll", headers=h, json=stamp | {"rule": "all_independent", "confirmed": True}
    ).json()["data"]
    now = first["due_at"]
    queue = "/api/v1/v3/reviews/due"
    occurrence = first["occurrence"]
    path = url + "/schedule"
    pause = stamp | {"action": "pause", "occurrence": occurrence, "revision": 0}
    assert client.get(queue, headers=h).json()["data"]["total"] == 1
    aid = stamp | {"occurrence": occurrence, "id": body["parts"][0]["id"], "aid": "hint"}
    assert client.post(url + "/aid", headers=h, json=aid).is_success
    assert client.post(path, headers=other, json=pause).status_code == 404
    assert client.post(path, headers=h, json=pause | {"version": 2}).status_code == 409
    assert client.post(path, headers=h, json=pause | {"occurrence": uuid4().hex}).status_code == 409
    paused = client.post(path, headers=h, json=pause).json()["data"]["schedule"]
    assert paused["paused"] and paused["due_at"] is None and paused["scheduled_at"] == now
    assert paused["revision"] == 1 and paused["occurrence"] == occurrence
    assert client.post(path, headers=h, json=pause).json()["data"]["schedule"] == paused
    assert client.get(queue, headers=h).json()["data"]["total"] == 0
    formal = body | {"mode": "scheduled", "occurrence": occurrence}
    assert client.post(url, headers=h, json=formal).status_code == 409
    resume = pause | {"action": "resume", "revision": 1}
    resumed = client.post(path, headers=h, json=resume).json()["data"]["schedule"]
    assert resumed["due_at"] == now and resumed["stage"] == 0 and not resumed["paused"]
    assert client.post(path, headers=h, json=pause).status_code == 409
    defer = pause | {"action": "defer", "revision": 2, "due_at": now + 60000}
    assert client.post(path, headers=h, json=defer | {"due_at": now}).status_code == 400
    later = client.post(path, headers=h, json=defer).json()["data"]["schedule"]
    assert later["occurrence"] == occurrence and later["policy"] == first["policy"]
    assert later["original_due_at"] == now and later["due_at"] == now + 60000
    assert client.post(path, headers=h, json=defer | {"due_at": now + 120000}).status_code == 409
    assert client.get(url, headers=h).json()["data"]["last"] is None
    assert client.get(queue, headers=h).json()["data"]["total"] == 0
    assert client.post(url, headers=h, json=formal).status_code == 409
    now += 60000
    assert client.get(queue, headers=h).json()["data"]["total"] == 1
    result = client.post(url, headers=h, json=formal).json()["data"]
    assert not result["advanced"] and result["independent"] == 1
    assert result["schedule"]["occurrence"] != occurrence
    assert client.post(path, headers=h, json=defer).status_code == 409
    assert client.post(url, headers=h, json=formal).json()["data"] == result


def test_card_adjustments_cannot_forget_aids_after_original_due(client, monkeypatch):
    now = 1780000000000
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    h, _, url, stamp, body = setup_card(client)
    schedule = client.post(
        url + "/enroll", headers=h, json=stamp | {"rule": "all_independent", "confirmed": True}
    ).json()["data"]
    now = schedule["due_at"]
    occurrence = schedule["occurrence"]

    def adjust(action, revision, **extra):
        change = stamp | dict(action=action, occurrence=occurrence, revision=revision, **extra)
        assert client.post(url + "/schedule", headers=h, json=change).is_success

    a, b = body["parts"]
    adjust("pause", 0)
    hint = stamp | dict(occurrence=occurrence, id=a["id"], aid="hint", if_due=True)
    result = client.post(url + "/aid", headers=h, json=hint).json()["data"]
    assert result["aids"] == {a["id"]: "hint"}
    adjust("resume", 1)
    adjust("defer", 2, due_at=now + 60000)
    practice = body | {"parts": [a, b | {"aid": "revealed"}]}
    assert client.post(url, headers=h, json=practice).is_success
    assert client.get(url, headers=h).json()["data"]["occurrence_aids"] == {
        a["id"]: "hint",
        b["id"]: "revealed",
    }
    item = stamp | {"id": int(url.split("/")[-2])}
    assert client.post(BASE + "/reveal", headers=h, json={"cards": [item]}).is_success
    now += 60000
    formal = body | {"command_id": uuid4().hex, "occurrence": occurrence, "mode": "scheduled"}
    receipt = client.post(url, headers=h, json=formal).json()["data"]
    assert receipt["independent"] == 0 and not receipt["advanced"]
    assert [part["aid"] for part in receipt["parts"]] == ["revealed", "revealed"]
    assert client.get(url, headers=h).json()["data"]["occurrence_aids"] == {}


def test_card_restart_keeps_old_receipts_and_rejects_late_aids(client, monkeypatch):
    import json

    from app.models.v3 import ClozeCycle

    now = 1780000000000
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    h, other, url, stamp, body = setup_card(client)
    item = stamp | {"id": int(url.split("/")[-2])}
    policy = {"version": 1, "kind": "custom", "minutes": [1]}
    initial = stamp | {"confirmed": True, "rule": "all_independent", "policy": policy}
    restart = initial | {"completed_cycle": 1}

    def enroll(request, headers=h):
        return client.post(url + "/enroll", headers=headers, json=request)

    def reveal(card):
        return client.post(BASE + "/reveal", headers=h, json={"cards": [card]})

    def answer(schedule):
        return body | dict(
            mode="scheduled", occurrence=schedule["occurrence"], command_id=uuid4().hex
        )

    assert enroll(restart).status_code == 409
    first = enroll(initial).json()["data"]
    assert enroll(restart).status_code == 409
    now = first["due_at"]
    old_view = item | {"practice_occurrence": first["occurrence"]}
    assert reveal(old_view).is_success
    assisted = answer(first)
    receipt = client.post(url, headers=h, json=assisted).json()["data"]
    assert receipt["independent"] == 0
    final = receipt["schedule"]
    now = final["due_at"]
    finished = client.post(url, headers=h, json=answer(final)).json()["data"]
    assert finished["schedule"]["complete"]
    assert enroll(restart, other).status_code == 404
    assert enroll(restart | {"confirmed": False}).status_code == 400
    assert enroll(restart | {"policy": None}).status_code == 400
    assert enroll(restart | {"created_at": "同号旧卡"}).status_code == 409
    assert enroll(restart | {"version": 2}).status_code == 409
    assert enroll(restart | {"completed_cycle": 2}).status_code == 409
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(enroll, [restart, restart]))
    new, retry = [r.json()["data"] for r in results]
    assert new == retry and new["policy"] == policy | {"cycle": 2}
    assert new["occurrence"] not in (None, final["occurrence"], first["occurrence"])
    assert new["due_at"] == new["aids_from"] == now + 60000
    assert new["stage"] == 0 and new["revision"] == 1
    assert client.get(url, headers=h).json()["data"]["last"] == finished
    assert client.post(url, headers=h, json=assisted).json()["data"] == receipt
    assert enroll(initial).status_code == 409
    assert enroll(restart | {"policy": policy | {"minutes": [2]}}).status_code == 409
    now = new["due_at"]
    for old in (item, old_view, item | {"practice_occurrence": None}):
        assert reveal(old).status_code == 409
    practice = body | {"parts": [p | {"aid": "hint"} for p in body["parts"]]}
    assert client.post(url, headers=h, json=practice).status_code == 409
    late = practice | {"practice_occurrence": first["occurrence"]}
    assert client.post(url, headers=h, json=late).status_code == 409
    assert client.post(url, headers=h, json=answer(first)).status_code == 409
    assert client.get(url, headers=h).json()["data"]["occurrence_aids"] == {}
    assert client.post(url, headers=h, json=answer(new)).json()["data"]["advanced"]
    # 不同周期结束后均无正式待结算实例，自由练习仍须分辨原周期。
    stale = practice | {"practice_occurrence": None}
    assert client.post(url, headers=h, json=stale).status_code == 409
    assert reveal(item | {"practice_occurrence": None}).status_code == 409
    completed = client.get(BASE, headers=h).json()["data"][0]["practice_occurrence"]
    assert completed == "completed-2"
    assert client.post(
        url, headers=h, json=practice | {"practice_occurrence": completed}
    ).is_success
    assert reveal(item | {"practice_occurrence": completed}).is_success
    # 首次重开请求的迟到重试不能再开第三个周期。
    assert enroll(restart).json()["data"]["complete"]
    third = enroll(restart | {"completed_cycle": 2}).json()["data"]
    assert third["policy"]["cycle"] == 3 and enroll(restart).status_code == 409
    now = third["due_at"]
    listed = client.get(BASE, headers=h).json()["data"][0]
    assert listed["practice_occurrence"] == third["occurrence"]
    current = practice | {"practice_occurrence": third["occurrence"], "command_id": uuid4().hex}
    assert client.post(url, headers=h, json=current).is_success
    assert client.get(url, headers=h).json()["data"]["occurrence_aids"] == {
        p["id"]: "hint" for p in body["parts"]
    }
    assert reveal(item | {"practice_occurrence": third["occurrence"]}).is_success
    assert client.get(url, headers=h).json()["data"]["occurrence_aids"] == {
        p["id"]: "revealed" for p in body["parts"]
    }
    with client.app.state.session_factory() as db:
        state = json.loads(db.get(ClozeCycle, (item["id"], stamp["version"])).state)
        assert [r["cycle"] for r in state["history"]] == [1, 1, 2]
        assert [r["previousPolicy"]["cycle"] for r in state["scheduleHistory"]] == [1, 2]
