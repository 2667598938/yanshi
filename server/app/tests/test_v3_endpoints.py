"""v3 端点：CRUD、鉴权隔离、校验、兑换、请假限额、打卡幂等、结转、总览。"""

import json
from datetime import UTC, datetime, timedelta, timezone

from sqlalchemy import select

from app.models import LearningRecord, PaperScore, StarEvent, User
from app.tests.test_attachment import register_friend
from app.tests.test_group_v1 import headers, push
from app.tests.test_room import session_record

CN = timezone(timedelta(hours=8))
BASE = "/api/v1/v3"


def today():
    return (datetime.now(UTC) + timedelta(hours=8)).date().isoformat()


def other_day(offset):
    return ((datetime.now(UTC) + timedelta(hours=8)).date() + timedelta(days=offset)).isoformat()


def session_today(rid, sec):
    """一场落在今天北京时间内的专注会话（避开午夜前后 startedAt 跨日）。

    直接定在今天北京时间 12:00 结束；study_date 由服务端按 startedAt
    的北京时间重算，必为今天。
    """
    noon = datetime.now(UTC).astimezone(CN).replace(hour=12, minute=0, second=0, microsecond=0)
    end_ms = int(noon.timestamp() * 1000)
    return {
        "id": rid,
        "type": "session",
        "subjectId": "math",
        "mode": "timer",
        "activityType": "practice",
        "plannedMin": max(1, (sec + 59) // 60),
        "actualSec": sec,
        "status": "done",
        "startedAt": end_ms - sec * 1000,
        "endedAt": end_ms,
        "date": today(),
        "note": "",
        "createdAt": end_ms,
    }


def test_no_token_is_401(client):
    assert client.get(f"{BASE}/cloze-cards").status_code == 401
    assert client.get(f"{BASE}/overview").status_code == 401


def test_cloze_crud_and_isolation(client):
    me = headers(client)
    friend = register_friend(client, me, "v3a@test.com", "研友A")
    created = client.post(
        f"{BASE}/cloze-cards",
        headers=me,
        json={"front": "___ is the capital of France", "answer": "Paris", "subject": "英语"},
    )
    assert created.status_code == 200, created.text
    card = created.json()["data"]
    assert client.get(f"{BASE}/cloze-cards", headers=friend).json()["data"] == []
    assert client.get(f"{BASE}/cloze-cards/{card['id']}", headers=friend).status_code == 404
    assert (
        client.put(
            f"{BASE}/cloze-cards/{card['id']}",
            headers=friend,
            json={"front": "x", "answer": "y"},
        ).status_code
        == 404
    )
    assert (
        client.put(
            f"{BASE}/cloze-cards/{card['id']}",
            headers=me,
            json={"front": "___ 是法国首都", "answer": "巴黎", "subject": "政治"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"{BASE}/cloze-cards", headers=me, json={"front": "", "answer": "x"}
        ).status_code
        == 400
    )
    assert client.post(f"{BASE}/cloze-cards", headers=me, json={"front": "x"}).status_code == 400
    rows = client.get(f"{BASE}/cloze-cards", headers=me, params={"subject": "政治"}).json()["data"]
    assert len(rows) == 1 and rows[0]["answer"] == "巴黎"
    assert client.delete(f"{BASE}/cloze-cards/{card['id']}", headers=me).status_code == 200
    assert client.get(f"{BASE}/cloze-cards/{card['id']}", headers=me).status_code == 404


def test_paper_scores_unique_and_filter(client):
    me = headers(client)
    body = {"year": 2025, "subject": "数学", "score": 132, "attempt": 1}
    initial = client.post(f"{BASE}/paper-scores", headers=me, json=body)
    assert initial.status_code == 200
    assert initial.json()["data"]["stars_awarded"] == 0
    dup = client.post(f"{BASE}/paper-scores", headers=me, json=body)
    assert dup.status_code == 409
    assert (
        client.post(
            f"{BASE}/paper-scores",
            headers=me,
            json={"year": 2025, "subject": "数学", "score": 140, "attempt": 2},
        ).status_code
        == 200
    )
    for attempt in (3, 7):
        reply = client.post(f"{BASE}/paper-scores", headers=me, json={**body, "attempt": attempt})
        assert reply.status_code == 200, reply.text
        assert reply.json()["data"]["attempt"] == attempt
        assert reply.json()["data"]["stars_awarded"] == 0
    for attempt in (0, 1.5):
        assert (
            client.post(
                f"{BASE}/paper-scores", headers=me, json={**body, "attempt": attempt}
            ).status_code
            == 400
        )
    rows = client.get(
        f"{BASE}/paper-scores", headers=me, params={"year": 2025, "subject": "数学"}
    ).json()["data"]
    assert [r["attempt"] for r in rows] == [1, 2, 3, 7]
    assert client.get(f"{BASE}/stars", headers=me).json()["data"]["balance"] == 0


def test_manual_score_does_not_change_credited_historic_starlight(client):
    me = headers(client)
    with client.app.state.session_factory.begin() as db:
        user_id = db.scalar(select(User.id).where(User.email == "admin@test.com"))
        db.add(StarEvent(user_id=user_id, source="paper", ref="legacy-paper", amount=5))
    result = client.post(
        f"{BASE}/paper-scores", headers=me, json={"year": 2025, "subject": "数学", "score": 123}
    )
    assert result.status_code == 200
    stars = client.get(f"{BASE}/stars", headers=me).json()["data"]
    assert stars["balance"] == 5
    assert [(row["source"], row["ref"]) for row in stars["events"]] == [("paper", "legacy-paper")]
    assert "paper" not in stars["rules"]


def test_paper_history_passes_the_legacy_window_without_mixing_accounts(client):
    me = headers(client)
    peer_email = "paper-history-peer@test.com"
    peer = register_friend(client, me, peer_email, "其他账号")
    with client.app.state.session_factory.begin() as db:
        owner_id = db.scalar(select(User.id).where(User.email == "admin@test.com"))
        peer_id = db.scalar(select(User.id).where(User.email == peer_email))
        db.add_all(
            PaperScore(user_id=owner_id, year=2024, subject="数学", attempt=attempt, score=90)
            for attempt in range(1, 502)
        )
        db.add(PaperScore(user_id=peer_id, year=2024, subject="数学", attempt=900, score=70))

    path = f"{BASE}/paper-scores"
    assert len(client.get(path, headers=me).json()["data"]) == 500
    cursor = 0
    rows = []
    for expected_size in (200, 200, 101):
        response = client.get(
            path, headers=me, params={"after_id": cursor, "limit": 200, "year": 2024}
        )
        assert response.status_code == 200
        page = response.json()["data"]
        assert len(page) == expected_size
        assert all(row["id"] > cursor for row in page)
        rows.extend(page)
        cursor = page[-1]["id"]
    assert [row["attempt"] for row in rows] == list(range(1, 502))
    assert len({row["id"] for row in rows}) == 501
    assert client.get(path, headers=me, params={"after_id": cursor}).json()["data"] == []
    assert [
        row["attempt"]
        for row in client.get(path, headers=peer, params={"after_id": 0}).json()["data"]
    ] == [900]


def test_focus_review_validation_and_list(client):
    me = headers(client)
    assert (
        client.post(
            f"{BASE}/focus-reviews", headers=me, json={"rating": 6, "note": "x"}
        ).status_code
        == 400
    )
    assert client.post(f"{BASE}/focus-reviews", headers=me, json={"rating": 0}).status_code == 400
    created = client.post(
        f"{BASE}/focus-reviews",
        headers=me,
        json={"session_id": "sess-1", "rating": 4, "note": "数学卡住了"},
    )
    assert created.status_code == 200, created.text
    rows = client.get(f"{BASE}/focus-reviews", headers=me, params={"session_id": "sess-1"}).json()[
        "data"
    ]
    assert len(rows) == 1 and rows[0]["note"] == "数学卡住了"


def test_rewards_redeem_balance(client):
    me = headers(client)
    rows = client.get(f"{BASE}/rewards", headers=me).json()["data"]
    assert len(rows) == 5 and all(r["official"] for r in rows)
    assert [r["title"] for r in rows] == [
        "看一集喜欢的剧",
        "喝一杯奶茶",
        "休息半天不学习",
        "买一本想要的书",
        "吃一顿大餐",
    ]
    big = next(r for r in rows if r["cost"] == 300)
    assert client.post(f"{BASE}/rewards/{big['id']}/redeem", headers=me).status_code == 400
    custom = client.post(
        f"{BASE}/rewards", headers=me, json={"title": "奖励自己一杯果茶", "cost": 5}
    ).json()["data"]
    assert client.post(f"{BASE}/rewards/{custom['id']}/redeem", headers=me).status_code == 400
    client.post(f"{BASE}/checkin", headers=me)  # +5
    client.post(
        f"{BASE}/paper-scores",
        headers=me,
        json={"year": 2024, "subject": "英语", "score": 75, "attempt": 1},
    )  # 手动录分不产生星光
    push(client, me, [session_record("reviewed", 600)])
    client.post(
        f"{BASE}/focus-reviews",
        headers=me,
        json={"session_id": "reviewed", "rating": 5, "note": "高效"},
    )  # +2
    assert client.get(f"{BASE}/stars", headers=me).json()["data"]["balance"] == 7
    redeemed = client.post(f"{BASE}/rewards/{custom['id']}/redeem", headers=me)
    assert redeemed.status_code == 200, redeemed.text
    assert redeemed.json()["data"]["balance"] == 2
    assert client.get(f"{BASE}/stars", headers=me).json()["data"]["balance"] == 2
    assert len(client.get(f"{BASE}/redemptions", headers=me).json()["data"]) == 1
    # 官方奖励不可改、不可删；他人自定义奖励不可见。
    assert (
        client.put(
            f"{BASE}/rewards/{big['id']}", headers=me, json={"title": "x", "cost": 1}
        ).status_code
        == 404
    )
    assert client.delete(f"{BASE}/rewards/{big['id']}", headers=me).status_code == 404
    friend = register_friend(client, me, "v3b@test.com", "研友B")
    assert (
        client.put(
            f"{BASE}/rewards/{custom['id']}",
            headers=friend,
            json={"title": "x", "cost": 1},
        ).status_code
        == 404
    )
    assert client.delete(f"{BASE}/rewards/{custom['id']}", headers=friend).status_code == 404


def test_checkin_idempotent_and_leave_limit(client):
    me = headers(client)
    first = client.post(f"{BASE}/checkin", headers=me).json()["data"]
    assert first == {"date": today(), "already": False, "stars_awarded": 5}
    second = client.post(f"{BASE}/checkin", headers=me).json()["data"]
    assert second == {"date": today(), "already": True, "stars_awarded": 0}
    assert client.get(f"{BASE}/stars", headers=me).json()["data"]["balance"] == 5
    # 本月 2 张：第 3 张 400；同一天重复 409。
    assert (
        client.post(
            f"{BASE}/leave-passes", headers=me, json={"date": today(), "reason": "生病"}
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"{BASE}/leave-passes", headers=me, json={"date": today(), "reason": "重复"}
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"{BASE}/leave-passes",
            headers=me,
            json={
                "date": other_day(1) if other_day(1)[:7] == today()[:7] else other_day(-1),
                "reason": "有事",
            },
        ).status_code
        == 200
    )
    assert (
        client.post(f"{BASE}/leave-passes", headers=me, json={"reason": "超额"}).status_code == 400
    )
    streak = client.get(f"{BASE}/streak", headers=me).json()["data"]
    assert streak["leave_used"] == 2 and streak["leave_limit"] == 2
    assert streak["streak"] >= 1


def test_streak_counts_focus_and_breaks_on_gap(client):
    me = headers(client)
    push(client, me, [session_record("sess-gap", 1800, other_day(-3))])
    push(client, me, [session_record("sess-y", 1800, other_day(-1))])
    client.post(f"{BASE}/checkin", headers=me)
    assert client.get(f"{BASE}/streak", headers=me).json()["data"]["streak"] == 2


def test_highlights_by_date(client):
    me = headers(client)
    created = client.post(f"{BASE}/highlights", headers=me, json={"text": "数学刷完一套真题"})
    assert created.status_code == 200, created.text
    rows = client.get(f"{BASE}/highlights", headers=me).json()["data"]
    assert len(rows) == 1 and rows[0]["text"] == "数学刷完一套真题"
    assert (
        client.get(f"{BASE}/highlights", headers=me, params={"date_": "2020-01-01"}).json()["data"]
        == []
    )
    assert client.delete(f"{BASE}/highlights/{rows[0]['id']}", headers=me).status_code == 200


def test_quick_slot_start_creates_real_task(client):
    me = headers(client)
    slot = client.post(
        f"{BASE}/quick-task-slots",
        headers=me,
        json={"title": "背 50 个单词", "subject": "英语", "minutes": 30, "sort": 1},
    ).json()["data"]
    started = client.post(f"{BASE}/quick-task-slots/{slot['id']}/start", headers=me)
    assert started.status_code == 200, started.text
    task = started.json()["data"]
    assert task["type"] == "task" and task["title"] == "背 50 个单词"
    assert task["dueDate"] == today() and task["estimatedMin"] == 30
    assert task["done"] == 0
    assert client.get(f"{BASE}/overview", headers=me).json()["data"]["tasks_total"] == 1


def test_bio_clock_toggle(client):
    me = headers(client)
    got = client.get(f"{BASE}/bio-clock", headers=me).json()["data"]
    assert len(got["items"]) == 8 and all(not i["done"] for i in got["items"])
    assert {i["period"] for i in got["items"]} == {"上午", "下午", "晚间"}
    assert (
        client.post(
            f"{BASE}/bio-clock", headers=me, json={"item_key": "nope", "done": True}
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"{BASE}/bio-clock", headers=me, json={"item_key": "wake", "done": True}
        ).status_code
        == 200
    )
    got = client.get(f"{BASE}/bio-clock", headers=me).json()["data"]
    assert next(i for i in got["items"] if i["key"] == "wake")["done"] is True
    assert (
        client.post(
            f"{BASE}/bio-clock", headers=me, json={"item_key": "wake", "done": False}
        ).status_code
        == 200
    )
    got = client.get(f"{BASE}/bio-clock", headers=me).json()["data"]
    assert next(i for i in got["items"] if i["key"] == "wake")["done"] is False


def test_admission_profile_calc_choices(client):
    me = headers(client)
    assert client.get(f"{BASE}/admission/profile", headers=me).json()["data"]["initial_full"] == 500
    saved = client.put(
        f"{BASE}/admission/profile",
        headers=me,
        json={
            "initial_total": 380,
            "initial_full": 500,
            "retest_total": 85,
            "retest_full": 100,
            "initial_weight": 0.6,
            "target_total": 400,
        },
    )
    assert saved.status_code == 200, saved.text
    calc = client.post(
        f"{BASE}/admission/calc",
        headers=me,
        json={"initial_score": 380, "retest_score": 85},
    ).json()["data"]
    assert calc["weighted_percent"] == 79.6 and calc["total"] == 398.0
    assert (
        client.post(
            f"{BASE}/admission/calc",
            headers=me,
            json={"initial_score": 501, "retest_score": 85},
        ).status_code
        == 400
    )
    choice = client.post(
        f"{BASE}/admission/choices",
        headers=me,
        json={"school": "复旦大学", "major": "计算机科学与技术"},
    ).json()["data"]
    assert (
        client.post(
            f"{BASE}/admission/choices",
            headers=me,
            json={"school": "复旦大学", "major": "计算机科学与技术"},
        ).status_code
        == 409
    )
    locked = client.post(f"{BASE}/admission/choices/{choice['id']}/lock", headers=me).json()["data"]
    assert locked["locked"] is True and locked["locked_at"]
    unlocked = client.post(f"{BASE}/admission/choices/{choice['id']}/unlock", headers=me).json()[
        "data"
    ]
    assert unlocked["locked"] is False and unlocked["locked_at"] is None
    friend = register_friend(client, me, "v3c@test.com", "研友C")
    assert (
        client.post(f"{BASE}/admission/choices/{choice['id']}/lock", headers=friend).status_code
        == 404
    )


def test_schedule_templates_apply(client):
    me = headers(client)
    templates = client.get(f"{BASE}/schedule-templates", headers=me).json()["data"]
    assert [t["key"] for t in templates] == ["foundation", "intensive", "sprint"]
    assert client.post(f"{BASE}/schedule-templates/nope/apply", headers=me).status_code == 404
    applied = client.post(f"{BASE}/schedule-templates/foundation/apply", headers=me).json()["data"]
    assert applied["created"] == 5 and applied["skipped"] == 0
    assert applied["exam_date"] == "2027-12-25"
    assert applied["nodes"][0]["target_date"] == "2026-12-25"
    nodes = client.get("/api/v1/time-nodes", headers=me).json()["data"]
    assert any(n["id"] == "tpl-foundation-0" for n in nodes)
    again = client.post(f"{BASE}/schedule-templates/foundation/apply", headers=me).json()["data"]
    assert again["created"] == 0 and again["skipped"] == 5


def test_rollover_moves_today_tasks(client):
    me = headers(client)
    task = {
        "id": "task-roll",
        "type": "task",
        "title": "做数学卷",
        "subjectId": "math",
        "dueDate": today(),
        "estimatedMin": 60,
        "acceptCriteria": "",
        "done": 0,
        "dayPeriod": "afternoon",
    }
    done_task = dict(task, id="task-done", title="已完成", done=1)
    other = dict(task, id="task-tomorrow", title="明天的", dueDate="2999-01-01")
    push(client, me, [task, done_task, other])
    result = client.post(f"{BASE}/tasks/rollover", headers=me).json()["data"]
    assert result["moved"] == 1 and result["task_ids"] == ["task-roll"]
    with client.app.state.session_factory() as db:
        task_body = json.loads(
            db.scalar(select(LearningRecord.body).where(LearningRecord.id == "task-roll"))
        )
    assert task_body["dayPeriod"] == "afternoon"
    assert task_body["dueDate"] == result["to"]
    assert client.get(f"{BASE}/overview", headers=me).json()["data"]["tasks_total"] == 1
    again = client.post(f"{BASE}/tasks/rollover", headers=me).json()["data"]
    assert again["moved"] == 0


def test_overview_aggregates(client):
    me = headers(client)
    empty = client.get(f"{BASE}/overview", headers=me).json()["data"]
    assert empty == {
        "date": today(),
        "tasks_done": 0,
        "tasks_total": 0,
        "focus_minutes_today": 0,
        "mistakes": 0,
        "stars": 0,
        "streak": 0,
        "papers": 0,
        "cloze_cards": 0,
    }
    client.post(f"{BASE}/checkin", headers=me)
    client.post(f"{BASE}/cloze-cards", headers=me, json={"front": "f", "answer": "a"})
    client.post(
        f"{BASE}/paper-scores",
        headers=me,
        json={"year": 2025, "subject": "政治", "score": 70, "attempt": 1},
    )
    # 专注事实直接写库：凌晨 0 点前后 30 分钟的会话 startedAt 会落在昨天，
    # 用同步推送无法稳定得到 study_date=今天；同步→事实→星光的链路已由
    # test_v3_stars_streak 覆盖，这里只测总览聚合本身。
    from sqlalchemy import select as _select

    from app.models import SessionFact as _SessionFact
    from app.models import User as _User

    rec = session_today("sess-ov", 1800)
    with client.app.state.session_factory() as _db:
        _uid = _db.scalar(_select(_User.id).where(_User.email == "admin@test.com"))
        _db.add(
            _SessionFact(
                user_id=_uid,
                record_id="sess-ov",
                started_at=rec["startedAt"],
                ended_at=rec["endedAt"],
                actual_sec=1800,
                study_date=today(),
                conflict=False,
            )
        )
        _db.commit()
    got = client.get(f"{BASE}/overview", headers=me).json()["data"]
    assert got["stars"] == 5  # 仅打卡 5（专注事实是直接写库的，不触发发星光）
    assert got["focus_minutes_today"] == 30
    assert got["streak"] == 1 and got["papers"] == 1 and got["cloze_cards"] == 1


def test_rollover_only_confirmed_open_tasks_on_same_day(client):
    me = headers(client)
    task = {
        "id": "confirmed",
        "type": "task",
        "title": "复习",
        "subjectId": "math",
        "dueDate": today(),
        "estimatedMin": 25,
        "acceptCriteria": "",
        "done": 0,
    }
    push(client, me, [task, dict(task, id="new"), dict(task, id="finished", done=1)])
    path = f"{BASE}/tasks/rollover"
    payload = {"date": today(), "task_ids": ["confirmed", "finished", "absent"]}
    assert client.post(path, headers=me, json={**payload, "date": "2000-01-01"}).status_code == 409
    assert client.post(path, headers=me, json={**payload, "task_ids": []}).status_code == 400
    assert client.post(path, headers=me, json=payload).json()["data"]["task_ids"] == ["confirmed"]
    assert client.post(path, headers=me, json=payload).json()["data"]["moved"] == 0
    assert client.post(path, headers=me).json()["data"]["task_ids"] == ["new"]


def test_mock_score_scale_feedback_and_isolation(client):
    me = headers(client)
    peer = register_friend(client, me, "mock-learner@test.com", "研友")
    path = f"{BASE}/paper-scores"
    body = {
        "subject": "英语一",
        "year": 2025,
        "score": 73.5,
        "total_score": 100,
        "elapsed_min": 165,
        "weak_point": "  长难句  ",
        "error_reason": "method",
    }
    for invalid in (
        {"score": 101},
        {"total_score": 0},
        {"elapsed_min": 1441},
        {"weak_point": " "},
        {"error_reason": "unknown"},
        {"score": True},
    ):
        assert client.post(path, headers=me, json={**body, **invalid}).status_code == 400
    saved = client.post(path, headers=me, json=body).json()["data"]
    assert saved["stars_awarded"] == 0
    assert saved["weak_point"] == "长难句"
    assert saved["error_reason"] == "method"
    assert saved["elapsed_min"] == 165
    assert saved["total_score"] == 100
    assert client.get(path, headers=peer).json()["data"] == []
    assert client.delete(f"{path}/{saved['id']}", headers=peer).status_code == 404
    assert client.get(path, headers=me).json()["data"][0]["weak_point"] == "长难句"


def test_scheduled_tasks_roll_over_without_moving_the_deadline(client):
    me = headers(client)
    task = {
        "id": "scheduled",
        "type": "task",
        "title": "背诵",
        "scheduledDay": today(),
        "dueDate": other_day(3),
        "done": 0,
    }
    push(client, me, [task, dict(task, id="other", scheduledDay=other_day(2), dueDate=today())])
    assert client.get(f"{BASE}/overview", headers=me).json()["data"]["tasks_total"] == 1
    result = client.post(
        f"{BASE}/tasks/rollover",
        headers=me,
        json={"date": today(), "task_ids": ["scheduled", "other"]},
    )
    assert result.json()["data"]["task_ids"] == ["scheduled"]
    with client.app.state.session_factory() as db:
        body = json.loads(
            db.scalar(select(LearningRecord.body).where(LearningRecord.id == "scheduled"))
        )
        assert body["scheduledDay"] == other_day(1)
        assert body["originalScheduledDay"] == today()
        assert body["dueDate"] == other_day(3)


def test_execution_date_and_completion_match_across_summaries(client):
    from app.modules.ai.services.ai_agent import today_summary
    from app.modules.ai.services.ai_context import account_context
    from app.tests.test_sync import op_id, send

    me = headers(client)
    task = {
        "type": "task",
        "id": "a",
        "done": "0",
        "title": "复习",
        "scheduledDay": today(),
        "dueDate": other_day(1),
    }
    push(
        client,
        me,
        [task, dict(task, id="b", title="预习", scheduledDay=other_day(1), dueDate=today())],
    )
    overview = client.get(f"{BASE}/overview", headers=me).json()["data"]
    assert (overview["tasks_total"], overview["tasks_done"]) == (1, 0)
    with client.app.state.session_factory() as db:
        assert today_summary(db, 1)["tasks"]["pending"] == 1
        summary = account_context(db, 1)
        assert summary["task_counts"]["today_pending"] == 1
        first = summary["tasks"]["pending"][0]
        assert (first["title"], first["due"], first["deadline"]) == ("复习", today(), other_day(1))
    for invalid in ({"id": "bad", "type": []}, {"type": "task", "title": "缺 ID"}):
        result = send(
            client,
            me,
            op_id(),
            [{"id": invalid.get("id", "None"), "expectedRevision": 0, "record": invalid}],
        )
        assert result.status_code == 400


def test_invalid_admission_score_preserves_previous_profile(client):
    me = headers(client)
    path = BASE + "/admission/profile"
    assert client.put(path, headers=me, json={"initial_total": 360}).status_code == 200
    for field, value in [
        ("retest_total", 101),
        ("initial_total", 501),
        ("target_total", 501),
        ("initial_total", True),
    ]:
        assert client.put(path, headers=me, json={field: value}).status_code == 400
    assert client.get(path, headers=me).json()["data"]["initial_total"] == 360
