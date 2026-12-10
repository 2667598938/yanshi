"""v3 星光发放：专注完成 / 任务完成只由真实行为触发，且同一行为只发一次。"""

import uuid

from app.tests.test_group_v1 import headers, push
from app.tests.test_room import session_record

BASE = "/api/v1/v3"


def push_rev(client, h, pairs):
    """pairs: [(record, expected_revision)]，按给定 revision 逐条同步。"""
    response = client.post(
        "/api/v1/sync/commands",
        headers=h,
        json={
            "operationId": str(uuid.uuid4()),
            "changes": [{"id": r["id"], "expectedRevision": rev, "record": r} for r, rev in pairs],
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _balance(client, h):
    return client.get(f"{BASE}/stars", headers=h).json()["data"]["balance"]


def _task(task_id, done):
    return {
        "id": task_id,
        "type": "task",
        "title": "背单词",
        "subjectId": "english",
        "dueDate": "2027-01-01",
        "estimatedMin": 30,
        "acceptCriteria": "",
        "done": done,
    }


def test_focus_session_awards_once(client):
    me = headers(client)
    push(client, me, [session_record("sess-star", 1800)])
    assert _balance(client, me) == 10
    # 同一会话再次同步（改 note 触发重算）不重复发。
    again = dict(session_record("sess-star", 1800), note="改了备注")
    push_rev(client, me, [(again, 1)])
    assert _balance(client, me) == 10
    # 不足 25 分钟的会话不发。
    push(client, me, [session_record("sess-short", 600)])
    assert _balance(client, me) == 10
    events = client.get(f"{BASE}/stars", headers=me).json()["data"]["events"]
    assert [(e["source"], e["amount"]) for e in events] == [("focus", 10)]


def test_task_done_transition_awards_once(client):
    me = headers(client)
    push(client, me, [_task("task-star", 0)])
    assert _balance(client, me) == 0
    push_rev(client, me, [(_task("task-star", 1), 1)])
    assert _balance(client, me) == 5
    # 已完成任务再次同步（改标题）不重复发。
    push_rev(client, me, [(dict(_task("task-star", 1), title="背单词（改）"), 2)])
    assert _balance(client, me) == 5
    # 取消完成再完成：同一任务只发一次，反复切换不能刷星光。
    push_rev(client, me, [(dict(_task("task-star", 0), title="背单词"), 3)])
    assert _balance(client, me) == 5
    push_rev(client, me, [(dict(_task("task-star", 1), title="背单词"), 4)])
    assert _balance(client, me) == 5
    push_rev(client, me, [(dict(_task("task-star", 0), title="背单词"), 5)])
    push_rev(client, me, [(dict(_task("task-star", 1), title="背单词"), 6)])
    assert _balance(client, me) == 5


def test_no_mint_endpoint(client):
    """不存在直接发星光的接口：余额只能由真实行为累计。"""
    me = headers(client)
    assert _balance(client, me) == 0
    assert client.post(f"{BASE}/stars", headers=me).status_code == 405


def test_paper_score_delete_recreate_does_not_refarm(client):
    me = headers(client)
    body = {"year": 2025, "subject": "数学", "score": 132, "attempt": 1}
    created = client.post(f"{BASE}/paper-scores", headers=me, json=body)
    assert created.json()["data"]["stars_awarded"] == 5
    assert _balance(client, me) == 5
    assert client.delete(
        f"{BASE}/paper-scores/{created.json()['data']['id']}", headers=me
    ).status_code == 200
    recreated = client.post(f"{BASE}/paper-scores", headers=me, json=body)
    assert recreated.status_code == 200
    assert recreated.json()["data"]["stars_awarded"] == 0
    assert _balance(client, me) == 5


def test_focus_review_awards_once_per_real_session(client):
    me = headers(client)
    # 伪造会话 id 的复盘不发星光，重复提交也不发。
    for _ in range(3):
        resp = client.post(
            f"{BASE}/focus-reviews",
            headers=me,
            json={"session_id": "sess-fake", "rating": 5, "note": "刷"},
        )
        assert resp.json()["data"]["stars_awarded"] == 0
    assert _balance(client, me) == 0
    # 会话后到同步时补发一次（复盘先于会话到达的正常竞态）。
    push(client, me, [session_record("sess-fake", 600)])
    assert _balance(client, me) == 2
    # 真实会话复盘发 2，重复提交不重复发。
    from datetime import datetime, timedelta, timezone

    earlier = datetime.now(timezone(timedelta(hours=8))) - timedelta(hours=2)
    push(client, me, [session_record("sess-real", 600, ended_at=earlier)])
    first = client.post(
        f"{BASE}/focus-reviews",
        headers=me,
        json={"session_id": "sess-real", "rating": 4, "note": "卡住"},
    )
    assert first.json()["data"]["stars_awarded"] == 2
    again = client.post(
        f"{BASE}/focus-reviews",
        headers=me,
        json={"session_id": "sess-real", "rating": 4, "note": "卡住"},
    )
    assert again.json()["data"]["stars_awarded"] == 0
    assert _balance(client, me) == 4
