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
            "changes": [
                {"id": r["id"], "expectedRevision": rev, "record": r}
                for r, rev in pairs
            ],
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _balance(client, h):
    return client.get(f"{BASE}/stars", headers=h).json()["data"]["balance"]


def _task(task_id, done):
    return {
        "id": task_id, "type": "task", "title": "背单词",
        "subjectId": "english", "dueDate": "2027-01-01", "estimatedMin": 30,
        "acceptCriteria": "", "done": done,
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
    # 取消完成再完成：算一次新的完成行为，再发 5。
    push_rev(client, me, [(dict(_task("task-star", 0), title="背单词"), 3)])
    assert _balance(client, me) == 5
    push_rev(client, me, [(dict(_task("task-star", 1), title="背单词"), 4)])
    assert _balance(client, me) == 10


def test_no_mint_endpoint(client):
    """不存在直接发星光的接口：余额只能由真实行为累计。"""
    me = headers(client)
    assert _balance(client, me) == 0
    assert client.post(f"{BASE}/stars", headers=me).status_code == 405
