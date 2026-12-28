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
    # 取消完成后再勾选仍是同一任务，不重复发。
    push_rev(client, me, [(dict(_task("task-star", 0), title="背单词"), 3)])
    assert _balance(client, me) == 5
    push_rev(client, me, [(dict(_task("task-star", 1), title="背单词"), 4)])
    assert _balance(client, me) == 5


def test_no_mint_endpoint(client):
    """不存在直接发星光的接口：余额只能由真实行为累计。"""
    me = headers(client)
    assert _balance(client, me) == 0
    assert client.post(f"{BASE}/stars", headers=me).status_code == 405


def test_task_award_recognizes_legacy_events_and_exact_ids(client):
    from app.models import StarEvent

    me = headers(client)
    with client.app.state.session_factory() as db:
        db.add(StarEvent(user_id=1, source="task", ref="a%_#b#5", amount=5))
        db.commit()
    push(client, me, [_task("a%_#b", 1)])
    assert _balance(client, me) == 5
    push(client, me, [_task("a%_", 1), _task("x" * 500, 1)])
    assert _balance(client, me) == 15


def test_review_before_sync_settles_once_only_for_own_session(client):
    from app.tests.test_attachment import register_friend

    me = headers(client)
    peer = register_friend(client, me, "study-peer@test.com", "复习同学")
    path = BASE + "/focus-reviews"
    form = {"session_id": "reviewed", "rating": 4, "note": "已总结"}
    first = client.post(path, headers=me, json=form).json()["data"]
    assert first["stars_awarded"] == 0
    push(client, peer, [session_record("reviewed", 600)])
    assert _balance(client, me) == _balance(client, peer) == 0
    push(client, me, [session_record("reviewed", 600)])
    assert _balance(client, me) == 2
    assert client.post(path, headers=me, json=form).json()["data"]["id"] == first["id"]
    assert client.post(path, headers=me, json=dict(form, rating=2)).status_code == 409
    assert client.post(path, headers=me, json={"rating": 5}).json()["data"]["stars_awarded"] == 0
    push_rev(client, me, [(session_record("reviewed", 600), 1)])
    assert _balance(client, me) == 2
    assert client.get(path, headers=peer).json()["data"] == []


def test_conflicted_review_does_not_award(client):
    me = headers(client)
    sess = session_record("conflict", 360)
    push(client, me, [sess, dict(sess, id="second")])
    response = client.post(
        BASE + "/focus-reviews", headers=me, json={"session_id": "conflict", "rating": 4}
    )
    assert response.json()["data"]["stars_awarded"] == 0
    assert _balance(client, me) == 0
