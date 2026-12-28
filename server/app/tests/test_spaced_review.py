from datetime import UTC, datetime

from app.modules.study.services import repetition
from app.tests.test_attachment import register_friend
from app.tests.test_group_v1 import headers, push
from app.tests.test_sync import op_id, send


def test_review_due_cas_replay_and_account_isolation(client, monkeypatch):
    owner = headers(client)
    friend = register_friend(client, owner, "once@test.com", "隔离测试")
    now = int(datetime(2026, 11, 1, 16, tzinfo=UTC).timestamp() * 1000)
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    record = {
        "id": "question",
        "type": "mistake",
        "subjectId": "math",
        "content": "问题",
        "analysis": "答案",
        "stage": 0,
        "nextReviewAt": now,
        "mastered": 0,
        "history": [],
    }
    push(
        client,
        owner,
        [
            record,
            dict(record, id="later", nextReviewAt=now + 1),
            dict(record, id="old", nextReviewAt="2026-11-01"),
            dict(record, id="final", stage=7, nextReviewAt=now - 1),
        ],
    )
    queue = "/api/v1/v3/mistakes/due"
    url = "/api/v1/v3/mistakes/review"
    assert client.get(queue).status_code == 401
    assert client.get(queue, headers=friend).json()["data"]["total"] == 0
    answer = {
        "operation_id": "same",
        "mistake_id": "question",
        "expected_revision": 1,
        "remembered": True,
    }
    assert client.post(url, headers=friend, json=answer).status_code == 404
    assert client.post(url, headers=owner, json=dict(answer, mistake_id="later")).status_code == 409
    listing = client.get(queue + "?limit=2", headers=owner).json()["data"]
    assert listing["total"] == 3
    assert [(item["id"], item["stage"]) for item in listing["items"]] == [("old", 3), ("final", 7)]
    assert "答案" not in str(listing)
    result = client.post(url, headers=owner, json=answer)
    assert result.status_code == 200, result.text
    saved = result.json()["data"]["record"]
    assert saved["history"][0]["date"] == "2026-11-02"
    assert saved["nextReviewAt"] == now + 30 * 60000
    assert client.post(url, headers=owner, json=answer).json() == result.json()
    assert client.post(url, headers=owner, json=dict(answer, remembered=False)).status_code == 409
    assert (
        client.post(url, headers=owner, json=dict(answer, operation_id="again")).status_code == 409
    )
    final = client.post(
        url, headers=owner, json=dict(answer, operation_id="last", mistake_id="final")
    )
    assert final.json()["data"]["record"]["mastered"] == 1
    legacy = client.post(
        url,
        headers=owner,
        json=dict(answer, operation_id="old", mistake_id="old", remembered=False),
    )
    assert legacy.json()["data"]["record"]["stage"] == 2
    assert client.get(queue, headers=owner).json()["data"]["total"] == 0
    now += 1800000
    second = client.post(
        url,
        headers=owner,
        json=dict(answer, operation_id="next", expected_revision=2, remembered=False),
    )
    assert second.json()["data"]["record"]["stage"] == 0
    assert len(second.json()["data"]["record"]["history"]) == 2


def test_offline_progress_must_follow_occurrences(client):
    me = headers(client)
    now = repetition.now_ms() - 7200000
    row = {
        "id": "q",
        "type": "mistake",
        "stage": 0,
        "history": [],
        "nextReviewAt": now,
        "mastered": 0,
    }
    push(client, me, [row])

    def write(record, rev=1):
        return send(client, me, op_id(), [{"id": "q", "expectedRevision": rev, "record": record}])

    first = repetition.advance(row, True, now)
    second = repetition.advance(first, False, first["nextReviewAt"])
    assert write(dict(row, stage=7)).status_code == 409
    assert write(dict(row, history=[{"at": now - 1, "remembered": True}])).status_code == 409
    assert write(dict(row, history=[{"at": now, "remembered": "no"}])).status_code == 400
    assert write(dict(first, nextReviewAt=now)).status_code == 409
    assert write(second).status_code == 200
    assert write(row, 2).status_code == 409
    edit = write({"type": "mistake", "id": "q", "chapter": "换元"}, 2).json()["data"]["changed"][0][
        "record"
    ]
    assert edit["stage"] == 0 and edit["history"] == second["history"]
    assert edit["nextReviewAt"] == second["nextReviewAt"]


def test_review_queue_seeds_new_cards_and_stale_answer_cannot_advance(client, monkeypatch):
    now = 1796058000000
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    me = headers(client)
    push(
        client, me, [{"id": "new", "type": "mistake", "stage": 0, "history": [], "content": "求导"}]
    )
    path = "/api/v1/v3/mistakes/due"
    assert client.get(path, headers=me).json()["data"]["total"] == 0
    now += 5 * 60_000
    data = client.get(path, headers=me).json()["data"]
    assert data["items"][0]["due_at"] == now
    from concurrent.futures import ThreadPoolExecutor

    def answer(key):
        return client.post(
            "/api/v1/v3/mistakes/review",
            headers=me,
            json={
                "operation_id": key,
                "mistake_id": "new",
                "expected_revision": 1,
                "remembered": True,
            },
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(answer, ["phone", "desktop"])) == [200, 409]
    records = client.get("/api/v1/sync/records", headers=me).json()["data"]["records"]
    assert len(records[0]["record"]["history"]) == 1


def test_rebased_offline_answer_reports_only_own_conflict_and_unblocks_other_writes(client):
    admin = headers(client)
    owner = register_friend(client, admin, "offline@test.invalid", "离线复习")
    now = repetition.now_ms() - 600_000
    row = {
        "id": "q",
        "type": "mistake",
        "content": "我的问题",
        "nextReviewAt": now,
        "stage": 0,
        "history": [],
    }
    push(client, admin, [dict(row, content="另一账号的记录")])
    push(client, owner, [row])
    cloud = repetition.advance(row, True, now)
    local = repetition.advance(row, False, now)

    def change(record, revision):
        return {"id": record["id"], "expectedRevision": revision, "record": record}

    assert send(client, owner, op_id(), [change(cloud, 1)]).status_code == 200
    task = change({"id": "other", "type": "task", "title": "今日任务"}, 0)
    stale = send(client, owner, op_id(), [task, change(local, 1)])
    assert stale.status_code == 409
    conflict = {"id": "q", "revision": 2, "record": cloud}
    assert stale.json()["data"] == {"conflicts": [conflict]}
    cursor = client.get("/api/v1/sync/records", headers=owner).json()["data"]["cursor"]

    # Choosing local rebases its original history onto the latest revision.
    for draft in (
        local,
        dict(cloud, stage=6),
        dict(cloud, history=[*cloud["history"], {"at": now, "remembered": True}]),
    ):
        result = send(client, owner, op_id(), [task, change(draft, 2)])
        assert result.status_code == 409
        assert result.json()["code"] == 40902
        assert result.json()["data"] == {"conflicts": [conflict]}
    delta = client.get(f"/api/v1/sync/records?since={cursor}", headers=owner).json()["data"]
    assert delta["records"] == [] and delta["cursor"] == cursor
    invalid = send(client, owner, op_id(), [change(dict(cloud, history="bad"), 2)])
    assert invalid.status_code == 400 and invalid.json()["data"] is None
    operation = op_id()
    saved = send(client, owner, operation, [task])
    assert saved.status_code == 200
    assert send(client, owner, operation, [task]).json() == saved.json()
    records = client.get("/api/v1/sync/records", headers=owner).json()["data"]["records"]
    assert {r["id"]: r for r in records} == {
        "q": conflict,
        "other": {"id": "other", "record": task["record"], "revision": 1},
    }
