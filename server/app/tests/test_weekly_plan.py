from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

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
