from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest

from app.modules.study.services import repetition
from app.tests.test_attachment import register_friend
from app.tests.test_group_v1 import headers, push
from app.tests.test_preferences import write
from app.tests.test_room import session_record

URL = "/api/v1/v3/weekly-plan"
NOW = datetime(2026, 11, 20, 12, tzinfo=repetition.CN)
TODAY = NOW.date().isoformat()


def plan(school="", budget=60):
    return {
        "planningBudgetMin": budget,
        "focusMin": 25,
        "examPlan": {
            "schoolKey": school,
            "major": "信息工程",
            "subjects": [
                {"id": "english", "target": 80, "total": 100},
                {"id": "math", "target": 125, "total": 150},
            ],
        },
    }


def setup(client, monkeypatch):
    monkeypatch.setattr(repetition, "now_ms", lambda: int(NOW.timestamp() * 1000))
    h = headers(client)
    assert write(client, h, "preferences", plan()).status_code == 200
    return h


def records(client, h):
    rows = client.get("/api/v1/sync/records", headers=h).json()["data"]["records"]
    return [row["record"] for row in rows if row["record"] and row["record"]["type"] == "task"]


def test_week_preview_uses_evidence_and_confirm_is_atomic(client, monkeypatch):
    h = setup(client, monkeypatch)
    assert client.get(URL).status_code == 401
    push(
        client,
        h,
        [
            {
                "type": "mistake",
                "id": "q",
                "subjectId": "math",
                "stage": 1,
                "chapter": "换元",
                "history": [{"remembered": False}],
                "nextReviewAt": repetition.now_ms() - 1000,
            }
        ],
    )
    paper = {"year": 2025, "subject": "数学", "score": 110, "total_score": 150}
    assert client.post("/api/v1/v3/paper-scores", headers=h, json=paper).status_code == 200
    current = client.get(URL, headers=h)
    assert current.status_code == 200, current.text
    data = current.json()["data"]
    assert len(data["days"]) == 7
    assert data["subjects"][1]["gap"] == 15
    first = data["days"][0]["items"][0]
    assert (
        first["subjectId"] == "math"
        and "到期" in first["title"]
        and "换元" in first["acceptCriteria"]
    )
    assert not records(client, h)
    body = {"operation_id": "one", "snapshot": data["snapshot"], "indexes": [0, 3]}

    def confirm(value):
        return client.post(URL + "/confirm", headers=h, json=value)

    for invalid in ([-1], [1, 1], [0, 20], [False], []):
        assert confirm(dict(body, indexes=invalid)).status_code == 400
    assert not records(client, h)
    with ThreadPoolExecutor(max_workers=2) as pool:
        sent = list(pool.map(confirm, [body, body]))
    assert [r.status_code for r in sent] == [200, 200]
    assert sent[0].json() == sent[1].json()
    assert confirm(dict(body, indexes=[1])).status_code == 409
    assert confirm(dict(body, operation_id="another")).status_code == 409
    saved = records(client, h)
    assert len(saved) == 2
    assert {row["subjectId"] for row in saved} == {"math", "english"}
    assert all(
        row["weeklyPractice"]
        and not row["dueDate"]
        and row["originalScheduledDay"] == row["scheduledDay"]
        for row in saved
    )
    rerun = client.get(URL, headers=h).json()["data"]["days"][0]
    assert rerun["reserved"] == 25 and [i["subjectId"] for i in rerun["items"]] == ["english"]


def test_school_switch_missing_catalog_and_account_scope(client, monkeypatch):
    h = setup(client, monkeypatch)
    friend = register_friend(client, h, "plan-friend@test.com", "隔离账号")
    assert write(client, friend, "preferences", plan()).status_code == 200
    original = client.get(URL, headers=h).json()["data"]["snapshot"]
    body = {"operation_id": "one", "snapshot": original, "indexes": [0]}
    assert client.post(URL + "/confirm", headers=friend, json=body).status_code == 409
    assert not records(client, friend)
    assert write(client, h, "profile", {"target_school": "tsinghua"}).status_code == 200
    assert client.get(URL, headers=h).status_code == 409
    assert client.post(URL + "/confirm", headers=h, json=body).status_code == 409
    assert write(client, h, "preferences", plan("tsinghua"), 1).status_code == 200
    reviewed = client.get(URL, headers=h)
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["data"]["school_key"] == "tsinghua"
    assert client.post(URL + "/confirm", headers=h, json=body).status_code == 409
    assert write(client, h, "profile", {"target_school": "not-in-my-catalog"}, 1).status_code == 200
    assert write(client, h, "preferences", plan("not-in-my-catalog"), 2).status_code == 200
    assert client.get(URL, headers=h).status_code == 409
    assert not records(client, h)


def test_usage_reservation_exam_limit_and_zero_budget(client, monkeypatch):
    h = setup(client, monkeypatch)
    assert (
        write(
            client, h, "profile", {"exam_date": (NOW.date() + timedelta(days=2)).isoformat()}
        ).status_code
        == 200
    )
    before = client.get(URL, headers=h).json()["data"]
    assert len(before["days"]) == 2
    monkeypatch.setattr(
        "app.modules.account.schemas.session.utcnow",
        lambda: NOW.replace(tzinfo=None) - timedelta(hours=8),
    )
    session = dict(session_record("worked", 600, ended_at=NOW), taskId="math-task")
    push(
        client,
        h,
        [
            {
                "type": "task",
                "id": "math-task",
                "title": "准备",
                "subjectId": "math",
                "estimatedMin": 20,
                "scheduledDay": TODAY,
            },
            session,
            {
                "type": "task",
                "id": "unknown",
                "title": "自习",
                "subjectId": "other",
                "dueDate": TODAY,
            },
        ],
    )
    after = client.get(URL, headers=h).json()["data"]
    assert after["spent"] == 10
    day = after["days"][0]
    assert (day["free"], day["unknown"], day["reserved"]) == (15, 1, 35)
    assert len(day["items"]) == 1
    item = day["items"][0]
    assert (item["subjectId"], item["phase"], item["estimatedMin"]) == ("english", "sprint", 15)
    assert (
        client.post(
            URL + "/confirm",
            headers=h,
            json={"operation_id": "stale", "snapshot": before["snapshot"], "indexes": [0]},
        ).status_code
        == 409
    )
    assert len(records(client, h)) == 2
    monkeypatch.setattr(
        repetition, "now_ms", lambda: int(NOW.replace(hour=23, minute=58).timestamp() * 1000)
    )
    assert not client.get(URL, headers=h).json()["data"]["days"][0]["items"]
    assert write(client, h, "preferences", plan(budget=0), 1).status_code == 200
    assert client.get(URL, headers=h).status_code == 400
    assert write(client, h, "profile", {"exam_date": TODAY}, 1).status_code == 200
    assert client.get(URL, headers=h).status_code == 409


def test_week_changes_roll_back_on_quota_and_retry(client, monkeypatch):
    from app.modules.sync.services import sync

    h = setup(client, monkeypatch)
    draft = client.get(URL, headers=h).json()["data"]
    body = {"operation_id": "capacity", "snapshot": draft["snapshot"], "indexes": [0, 1]}
    with monkeypatch.context() as mp:
        mp.setattr(sync, "MAX_TOTAL_RECORDS", 2)
        assert client.post(URL + "/confirm", headers=h, json=body).status_code == 413
    assert records(client, h) == []
    assert client.post(URL + "/confirm", headers=h, json=body).status_code == 200
    assert len(records(client, h)) == 2


def multi_subject_plan(client, h, budget):
    ids = [f"sub{i}" for i in range(12)]
    push(client, h, [{"type": "subject", "id": sid, "name": sid} for sid in ids])
    prefs = plan(budget=budget)
    prefs["examPlan"]["subjects"] = [{"id": sid, "target": 85, "total": 100} for sid in ids]
    assert write(client, h, "preferences", prefs).status_code == 200


@pytest.mark.parametrize("budget,covered", [(5, 7), (25, 7), (60, 12)])
def test_week_coverage_reconciles_every_subject_without_extending_budget(
    client, monkeypatch, budget, covered
):
    monkeypatch.setattr(repetition, "now_ms", lambda: int(NOW.timestamp() * 1000))
    h = headers(client)
    multi_subject_plan(client, h, budget)
    preview = client.get(URL, headers=h).json()["data"]
    assert len(preview["subjects"]) == 12
    assert sum(s["suggested_minutes"] > 0 for s in preview["subjects"]) == covered
    assert sum(s["suggested_minutes"] for s in preview["subjects"]) == 7 * budget
    for s in preview["subjects"]:
        total = 0
        assert len(s["coverage"]) == len(preview["days"]) == 7
        for day, entry in zip(preview["days"], s["coverage"], strict=True):
            assert sum(item["estimatedMin"] for item in day["items"]) <= budget
            minutes = sum(
                item["estimatedMin"] for item in day["items"] if item["subjectId"] == s["id"]
            )
            assert entry == {
                "date": day["date"],
                "reason": "suggested" if minutes else "insufficient_time",
                "minutes": minutes,
            }
            total += minutes
        assert s["suggested_minutes"] == total
    assert not records(client, h)


def test_day_cap_and_existing_tasks_are_distinct_from_time_shortage(client, monkeypatch):
    monkeypatch.setattr(repetition, "now_ms", lambda: int(NOW.timestamp() * 1000))
    h = headers(client)
    multi_subject_plan(client, h, 180)
    tomorrow = (NOW.date() + timedelta(days=1)).isoformat()
    assert write(client, h, "profile", {"exam_date": tomorrow}).status_code == 200
    task = {
        "type": "task",
        "id": "booked",
        "title": "今日任务",
        "subjectId": "sub0",
        "dueDate": TODAY,
    }
    push(
        client,
        h,
        [
            task,
            dict(
                task,
                id="moved",
                subjectId="sub1",
                scheduledDay=tomorrow,
                weeklyPractice=True,
                originalScheduledDay=TODAY,
            ),
            dict(task, id="done", subjectId="sub2", done=1),
        ],
    )
    other = register_friend(client, h, "occupied@test.invalid", "其他用户")
    push(client, other, [dict(task, subjectId="sub3")])
    result = client.get(URL, headers=h).json()["data"]
    (day,) = result["days"]
    assert (day["reserved"], day["free"], len(day["items"])) == (25, 155, 3)
    assert [s["coverage"][0]["reason"] for s in result["subjects"]] == [
        "existing_task",
        "original_slot",
        "existing_task",
        *(["suggested"] * 3),
        *(["daily_limit"] * 6),
    ]
    assert all(len(s["coverage"]) == 1 for s in result["subjects"])
    assert sum(s["suggested_minutes"] for s in result["subjects"]) == 75
    assert all(r["dueDate"] == TODAY for r in records(client, h))
    monkeypatch.setattr(
        repetition, "now_ms", lambda: int(NOW.replace(hour=23, minute=59).timestamp() * 1000)
    )
    late = client.get(URL, headers=h).json()["data"]
    assert all(s["suggested_minutes"] == 0 for s in late["subjects"])
    assert late["subjects"][3]["coverage"][0]["reason"] == "insufficient_time"


def test_subject_mismatch_does_not_reduce_reservation(client, monkeypatch):
    h = setup(client, monkeypatch)
    monkeypatch.setattr(
        "app.modules.account.schemas.session.utcnow",
        lambda: NOW.replace(tzinfo=None) - timedelta(hours=8),
    )
    push(
        client,
        h,
        [
            {
                "type": "task",
                "id": "lang",
                "title": "精读",
                "subjectId": "english",
                "estimatedMin": 20,
                "scheduledDay": TODAY,
            },
            dict(session_record("math-session", 600, ended_at=NOW), taskId="lang"),
        ],
    )
    data = client.get(URL, headers=h).json()["data"]
    assert data["spent"] == 10
    assert data["days"][0]["reserved"] == 20
    assert data["days"][0]["free"] == 30


def test_offline_weekly_duplicate_is_held_without_overwriting(client, monkeypatch):
    from app.tests.test_sync import op_id, send, task

    h = setup(client, monkeypatch)
    item = dict(
        task("first"),
        subjectId="math",
        weeklyPractice=True,
        scheduledDay=TODAY,
        originalScheduledDay=TODAY,
    )

    def create(*items):
        return send(
            client, h, op_id(), [{"id": t["id"], "expectedRevision": 0, "record": t} for t in items]
        )

    moved = dict(item, scheduledDay="2026-11-21")
    assert create(moved).is_success
    duplicate = dict(item, id="second", title="离线计划")
    res = create(task("unrelated"), duplicate)
    assert res.status_code == 409
    assert res.json()["code"] == 40902
    (conflict,) = res.json()["data"]["conflicts"]
    assert conflict["weekly_slot"] == TODAY
    assert conflict["id"] == "second" and conflict["record"] is None and conflict["revision"] == 0
    assert [t["id"] for t in records(client, h)] == ["first"]
    assert create(dict(duplicate, weeklyPractice=False)).is_success
    assert len(records(client, h)) == 2


def test_offline_weekly_conflict_in_one_batch(client, monkeypatch):
    from app.tests.test_sync import op_id, send, task

    h = setup(client, monkeypatch)
    changes = [
        {
            "id": key,
            "expectedRevision": 0,
            "record": dict(
                task(key),
                weeklyPractice=True,
                subjectId="english",
                scheduledDay=TODAY,
                originalScheduledDay=TODAY,
            ),
        }
        for key in ("one", "two")
    ]
    assert send(client, h, op_id(), changes).status_code == 409
    assert not records(client, h)


def test_offline_weekly_moved_to_occupied_day(client, monkeypatch):
    from app.tests.test_sync import op_id, send, task

    h = setup(client, monkeypatch)
    day = "2026-11-21"
    cloud = dict(task("cloud"), scheduledDay=day)
    moved = dict(task("moved"), weeklyPractice=True, scheduledDay=day, originalScheduledDay=TODAY)
    for entry, expected in ((cloud, 200), (moved, 409)):
        result = send(
            client, h, op_id(), [{"id": entry["id"], "expectedRevision": 0, "record": entry}]
        )
        assert result.status_code == expected
    assert result.json()["data"]["conflicts"][0]["weekly_slot"] == day
    assert [item["id"] for item in records(client, h)] == ["cloud"]


def test_offline_weekly_all_occupied_slots_are_reported(client, monkeypatch):
    from app.tests.test_sync import op_id, send, task

    h = setup(client, monkeypatch)

    def save(prefix):
        changes = []
        for i, day in enumerate((TODAY, "2026-11-21")):
            entry = dict(task(prefix + str(i)), weeklyPractice=True, scheduledDay=day)
            changes.append({"id": entry["id"], "expectedRevision": 0, "record": entry})
        return send(client, h, op_id(), changes)

    assert save("cloud").is_success
    result = save("offline")
    assert result.status_code == 409
    conflicts = result.json()["data"]["conflicts"]
    assert [item["id"] for item in conflicts] == ["offline0", "offline1"]
    assert sorted(item["id"] for item in records(client, h)) == ["cloud0", "cloud1"]
