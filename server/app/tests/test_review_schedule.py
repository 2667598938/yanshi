"""REV-D04。错题轮次的暂停、恢复、延期只改变排期，不结算。"""

from concurrent.futures import ThreadPoolExecutor

from app.modules.study.services import repetition
from app.tests.test_attachment import register_friend
from app.tests.test_group_v1 import headers, push
from app.tests.test_sync import op_id, send

ROOT = "/api/v1/v3/mistakes/"


def test_review_schedule_history_is_scoped_and_cas(client, monkeypatch):
    owner = headers(client)
    other = register_friend(client, owner, "scope@example.invalid", "另一位学员")
    now = 1780800000000
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    row = {"id": "m", "type": "mistake", "stage": 0, "nextReviewAt": now, "history": []}
    push(client, owner, [row])

    def due():
        return client.get(ROOT + "due", headers=owner).json()["data"]["total"]

    def act(action, rev, key, who=owner, **options):
        return client.post(
            ROOT + "schedule",
            headers=who,
            json=dict(
                operation_id=key, mistake_id="m", expected_revision=rev, action=action, **options
            ),
        )

    assert due() == 1
    assert act("pause", 1, "first", other).status_code == 404
    with ThreadPoolExecutor(2) as pool:
        saved = list(pool.map(lambda _: act("pause", 1, "first"), range(2)))
    assert saved[0].is_success and saved[0].json() == saved[1].json()
    assert due() == 0
    answer = dict(mistake_id="m", expected_revision=2, operation_id="blocked", remembered=True)
    assert client.post(ROOT + "review", headers=owner, json=answer).status_code == 409
    assert act("resume", 2, "first").status_code == 409
    assert act("resume", 1, "different").status_code == 409
    assert act("resume", 2, "resume").is_success and due() == 1
    assert act("defer", 3, "invalid", due_at=now).status_code == 400
    postponed = act("defer", 3, "later", due_at=now + 60000)
    assert postponed.is_success and due() == 0
    assert act("defer", 3, "later", due_at=now + 60000).json() == postponed.json()
    assert act("defer", 4, "more", due_at=now + 120000).is_success
    changed = act("pause", 5, "stop").json()["data"]["record"]
    assert changed["history"] == [] and changed["stage"] == 0
    events = changed["scheduleHistory"]
    assert [item["action"] for item in events] == ["pause", "resume", "defer", "defer", "pause"]
    assert all(item["originalDueAt"] == now for item in events)
    tamper = {**changed, "reviewPaused": False, "scheduleHistory": []}
    result = send(client, owner, op_id(), [{"id": "m", "expectedRevision": 6, "record": tamper}])
    assert result.status_code == 409
    assert act("resume", 6, "restart").is_success
    now += 120000
    assert due() == 1
    final = client.post(
        ROOT + "review", headers=owner, json=dict(answer, expected_revision=7, operation_id="real")
    )
    assert final.is_success
    result = final.json()["data"]["record"]
    assert (
        result["stage"] == 1 and len(result["history"]) == 1 and len(result["scheduleHistory"]) == 6
    )
    assert due() == 0


def test_review_policy_cycles(client, monkeypatch):
    owner = headers(client)
    now = 1780800000000
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    original = {
        "id": "m",
        "type": "mistake",
        "stage": 8,
        "nextReviewAt": None,
        "mastered": 1,
        "history": [{"remembered": True, "at": now - 10000}],
    }
    push(client, owner, [original])

    def enroll(rev, policy, **fields):
        return client.post(
            ROOT + "schedule",
            headers=owner,
            json={
                "mistake_id": "m",
                "expected_revision": rev,
                "operation_id": "cycle" + str(rev),
                "action": "restart",
                "policy": policy,
                **fields,
            },
        )

    assert enroll(1, "adaptive").status_code == 400
    assert enroll(1, "custom", intervals=[10, 0]).status_code == 400
    assert enroll(1, "custom", intervals=[30, 10]).status_code == 400
    saved = enroll(1, "custom", intervals=[10, 45])
    assert saved.is_success
    assert enroll(1, "custom", intervals=[10, 45]).json() == saved.json()
    row = saved.json()["data"]["record"]
    assert row["nextReviewAt"] == now + 600000 and row["history"] == original["history"]
    assert row["reviewPolicy"] == {"kind": "custom", "version": 1, "cycle": 2, "minutes": [10, 45]}
    assert not row["mastered"] and row["stage"] == 0
    assert enroll(2, "graded").status_code == 409
    forged = {**row, "reviewPolicy": dict(row["reviewPolicy"], minutes=[1])}
    assert (
        send(
            client, owner, op_id(), [{"id": "m", "record": forged, "expectedRevision": 2}]
        ).status_code
        == 409
    )
    now += 600000
    monkeypatch.setattr(repetition, "INTERVALS", (1, 2, 3))

    def answer(rev):
        return client.post(
            ROOT + "review",
            headers=owner,
            json=dict(mistake_id="m", operation_id=op_id(), expected_revision=rev, remembered=True),
        ).json()["data"]["record"]

    next_row = answer(2)
    assert next_row["nextReviewAt"] == now + 45 * 60000
    assert next_row["history"][-1]["cycle"] == 2
    now += 45 * 60000
    assert answer(3)["mastered"] == 1
    new = enroll(4, "graded").json()["data"]["record"]
    assert new["reviewPolicy"]["cycle"] == 3 and len(new["history"]) == 3
    assert new["nextReviewAt"] == now + 86400000
    assert new["scheduleHistory"][-1]["previousPolicy"] == row["reviewPolicy"]
    assert client.post(
        ROOT + "schedule",
        headers=owner,
        json={
            "mistake_id": "m",
            "action": "pause",
            "expected_revision": 5,
            "operation_id": op_id(),
        },
    ).is_success
    fixed = enroll(6, "fixed").json()["data"]["record"]
    assert fixed["reviewPolicy"]["minutes"] == [1, 2, 3] and fixed["stage"] == 0
    assert fixed["nextReviewAt"] == now + 60000


def test_offline_edit_cannot_rewrite_history_or_settle_future(client, monkeypatch):
    owner = headers(client)
    now = 1780800000000
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    row = {
        "id": "locked",
        "type": "mistake",
        "stage": 0,
        "nextReviewAt": now + 60000,
        "history": [{"remembered": False, "at": now - 600000}],
    }
    push(client, owner, [row])

    def save(record):
        return send(
            client, owner, op_id(), [{"id": "locked", "expectedRevision": 1, "record": record}]
        )

    future = repetition.advance(row, True, now + 60000)
    assert save(future).status_code == 409
    altered = dict(row, history=[dict(row["history"][0], remembered=0)])
    assert save(altered).status_code == 409
    now += 60000
    assert save(future).is_success
