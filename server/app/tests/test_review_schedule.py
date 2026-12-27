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
