"""PLAN-D05 · 有限重复任务生成、单次改期、并发与重放。"""

from concurrent.futures import ThreadPoolExecutor

import pytest

from app.models import LearningRecord
from app.tests.test_group_v1 import headers
from app.tests.test_sync import op_id, send

URL = "/api/v1/v3/task-series"
RULE = {"frequency": "daily", "start": "2028-01-31", "count": 3}


@pytest.mark.parametrize(
    ("rule", "days"),
    [
        (RULE, ["2028-01-31", "2028-02-01", "2028-02-02"]),
        ({**RULE, "frequency": "monthly"}, ["2028-01-31", "2028-03-31", "2028-05-31"]),
        (
            {**RULE, "frequency": "weekdays", "start": "2028-02-04"},
            ["2028-02-04", "2028-02-07", "2028-02-08"],
        ),
        (
            {**RULE, "frequency": "weekly", "weekdays": [1, 3], "interval": 2},
            ["2028-01-31", "2028-02-02", "2028-02-14"],
        ),
        (
            {"start": "2028-02-28", "frequency": "daily", "until": "2028-03-01"},
            ["2028-02-28", "2028-02-29", "2028-03-01"],
        ),
    ],
)
def test_preview_repeat_rule(client, rule, days):
    admin = headers(client)
    res = client.post(URL + "/preview", headers=admin, json=rule)
    assert res.is_success and res.json()["data"]["dates"] == days
    with client.app.state.session_factory() as db:
        assert db.query(LearningRecord).count() == 0


def test_confirm_repeat_concurrently_and_reschedule_one(client):
    admin = headers(client)
    key = op_id()
    dates = ["2028-01-31", "2028-02-01", "2028-02-02"]
    body = {
        "series_id": key,
        "confirmed": True,
        "rule": RULE,
        "dates": dates,
        "task": {"title": "定积分", "subjectId": "math", "estimatedMin": 30},
    }

    def create(**updates):
        return client.post(URL, headers=admin, json=body | updates)

    assert client.post(URL, json=body).status_code == 401
    assert create(confirmed=False).status_code == 400
    assert create(dates=dates[:-1]).status_code == 409
    assert create(task={"title": "伪造", "done": 1}).status_code == 400
    for params in [
        {"count": 31},
        {"count": 0},
        {"interval": 0},
        {"until": "2029-01-01"},
        {"weekdays": [1]},
    ]:
        assert client.post(URL + "/preview", headers=admin, json=RULE | params).status_code == 400
    with ThreadPoolExecutor(2) as workers:
        results = list(workers.map(lambda _: create(), range(2)))
    assert results[0].is_success and results[0].json() == results[1].json()
    receipt = results[0].json()["data"]
    assert client.get(URL + "/" + key, headers=admin).json()["data"] == receipt
    from app.tests.test_attachment import register_friend

    other = register_friend(client, admin, "another@test.invalid", "另一学员")
    assert client.get(URL + "/" + key, headers=other).status_code == 404
    assert create(task={"title": "篡改"}).status_code == 409

    def read():
        return [
            x["record"]
            for x in client.get("/api/v1/sync/records", headers=admin).json()["data"]["records"]
            if x["record"] and x["record"].get("recurringSeries")
        ]

    first, second, third = sorted(read(), key=lambda x: x["scheduledDay"])
    assert [a["id"] for a in (first, second, third)] == receipt["task_ids"]
    assert first["recurringSeries"]["zone"] == "Asia/Shanghai"

    def update(row, value, rev=1):
        return send(
            client, admin, op_id(), [{"id": row["id"], "expectedRevision": rev, "record": value}]
        )

    bad = {**first, "recurringSeries": third["recurringSeries"]}
    assert update(first, bad).status_code == 409
    moved = {**first, "scheduledDay": "2028-02-06"}
    moved.pop("recurringSeries")
    assert update(first, moved).is_success
    assert update(third, None).is_success
    assert create().json()["data"] == receipt
    rows = {a["id"]: a for a in read()}
    assert len(rows) == 2 and rows[second["id"]] == second
    current = rows[first["id"]]
    assert current["originalScheduledDay"] == dates[0]
    assert current["recurringSeries"] == {**first["recurringSeries"], "exception": True}
    assert update(first, moved).status_code == 409
    assert update(third, third, 2).status_code == 409


def test_roll_series_retains_calendar_and_stable_members(client):
    from app.tests.test_room_grants import pair

    admin, other, _ = pair(client)
    key = op_id()
    base = URL + "/" + key
    rule = RULE | {"frequency": "monthly"}
    body = {
        "series_id": key,
        "confirmed": True,
        "rule": rule,
        "dates": ["2028-01-31", "2028-03-31", "2028-05-31"],
        "task": {"title": "月末复盘", "estimatedMin": 20},
    }
    original = client.post(URL, headers=admin, json=body).json()["data"]
    anchor = original["task_ids"][0]
    ask = {"count": 2}
    preview = base + "/roll/preview"
    response = client.post(preview, headers=admin, json=ask)
    assert response.is_success, response.text
    plan = response.json()["data"]
    assert plan["dates"] == ["2028-07-31", "2028-08-31"]
    assert plan["task"]["title"] == "月末复盘"
    assert client.post(preview, headers=other, json=ask).status_code == 404
    assert client.post(preview, headers=admin, json={"count": 31}).status_code == 400
    payload = ask | {"confirmed": True, "snapshot": plan["snapshot"], "operation_id": op_id()}

    def roll(arg):
        return client.post(base + "/roll", headers=admin, json=arg)

    assert roll(payload | {"count": 1}).status_code == 409
    with ThreadPoolExecutor(2) as workers:
        results = list(workers.map(roll, [payload, payload]))
    assert results[0].is_success and results[0].json() == results[1].json()
    assert roll(payload | {"operation_id": op_id()}).status_code == 409
    ids = results[0].json()["data"]["task_ids"]
    assert ids == ["task_occ_" + key + "_" + d for d in plan["dates"]]
    assert client.get(base, headers=admin).json()["data"] == original
    edit = {
        "scope": "following",
        "anchor": anchor,
        "anchor_revision": 1,
        "task": {"title": "新标题"},
    }
    changes = client.post(base + "/edit/preview", headers=admin, json=edit).json()["data"][
        "changes"
    ]
    assert [c["id"] for c in changes] == original["task_ids"] + ids
    assert send(
        client, admin, op_id(), [{"id": ids[-1], "record": None, "expectedRevision": 1}]
    ).is_success
    assert roll(payload).json() == results[0].json()
    next_plan = client.post(preview, headers=admin, json=ask).json()["data"]
    assert next_plan["dates"] == ["2028-10-31", "2028-12-31"]
    with client.app.state.session_factory() as db:
        assert db.get(LearningRecord, (1, ids[-1])).deleted
        assert db.get(LearningRecord, (1, anchor)).revision == 1
