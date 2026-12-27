"""Regressions from a student's daily workflow using synthetic records."""

import asyncio
import json
from datetime import UTC, timedelta, timezone

import httpx
import pytest

from app.errors import ApiError
from app.models import LearningRecord
from app.modules.ai.services import ai
from app.modules.ai.services.ai_context import account_context
from app.tests.ai_history_fixtures import historical_reply, history_owner
from app.tests.test_ai import friend
from app.tests.test_current_workflows import admin, me
from app.tests.test_group_v1 import push
from app.tests.test_room_grants import grant
from app.time import utcnow


def test_pauses_excluded_from_room_display_and_background_keeps_co_study(client, friend):
    ah, uid = admin(client), me(client, friend)
    now = int(utcnow().replace(tzinfo=UTC).timestamp() * 1000)
    body = {
        "device_id": "student-laptop",
        "room_id": 1,
        "status": "focusing",
        "focus_started_at": now - 1800000,
        "focus_elapsed_sec": 600,
    }
    assert client.post("/api/v1/group/presence", headers=friend, json=body).status_code == 200
    state = client.get("/api/v1/rooms/1", headers=ah).json()["data"]
    member = next(m for m in state["members"] if m["user_id"] == uid)
    assert member["presence"]["status"] == "focusing"
    assert "focus_sec" not in member["presence"]
    assert "focus_started_at" not in member["presence"]
    grant(client, friend, 1, ["live_timer"])
    state = client.get("/api/v1/rooms/1", headers=ah).json()["data"]
    member = next(m for m in state["members"] if m["user_id"] == uid)
    assert "subject_name" not in member["presence"]
    assert 600 <= member["presence"]["focus_sec"] <= 602
    grant(client, friend, 1, [])
    state = client.get("/api/v1/rooms/1", headers=ah).json()["data"]
    member = next(m for m in state["members"] if m["user_id"] == uid)
    assert "focus_sec" not in member["presence"]
    assert (
        client.post(
            "/api/v1/group/presence", headers=friend, json={**body, "status": "away"}
        ).status_code
        == 200
    )
    group = client.get("/api/v1/group/members", headers=ah).json()["data"]
    away = next(m for m in group if m["id"] == uid)
    assert away["status"] == "away" and away["roomId"] == 1 and "暂离" in away["statusText"]
    client.put("/api/v1/users/me", headers=friend, json={"is_private_mode": True})
    hidden = next(
        m for m in client.get("/api/v1/group/members", headers=ah).json()["data"] if m["id"] == uid
    )
    assert hidden["status"] == "private" and hidden["roomId"] is None and hidden["isOnline"] is None


@pytest.mark.parametrize("reason", ["length", "content_filter"])
def test_upstream_noncompletion_and_historical_partial_reply(
    client, history_owner, monkeypatch, reason
):
    partial = (
        '计划尚未结束\n```yanshi_tasks\n{"tasks":[{"title":"高数训练","estimated_min":30}]}\n```'
    )

    def handler(request):
        frames = [
            json.dumps({"choices": [{"delta": {"content": partial}}]}, ensure_ascii=False),
            json.dumps({"choices": [{"delta": {}, "finish_reason": reason}]}),
            "[DONE]",
        ]
        return httpx.Response(200, text="".join(f"data: {frame}\n\n" for frame in frames))

    original = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs),
    )
    chunks = []

    async def read_stream():
        async for chunk in ai.stream_openai(
            "https://example.com/v1", "synthetic-key", "fixture", []
        ):
            chunks.append(chunk)

    with pytest.raises(ApiError) as error:
        asyncio.run(read_stream())
    assert (error.value.status, error.value.code) == (502, 50202)
    assert chunks == [{"delta": partial}]

    cid, mid = historical_reply(
        client, history_owner, partial, trace={"interrupted": True, "failed": True}
    )
    message = client.get(f"/api/v1/ai/conversations/{cid}", headers=history_owner).json()["data"][
        "messages"
    ][-1]
    assert message["interrupted"] and message["failed"] and message["content"] == partial
    assert message["suggested_tasks"] == []
    response = client.post(
        f"/api/v1/ai/messages/{mid}/import-tasks", headers=history_owner, json={"confirmed": True}
    )
    assert response.status_code == 400 and "中断" in response.json()["message"]


def test_summary_preserves_today_amid_overdue_backlog_with_hard_byte_bound(client, friend):
    now = utcnow()
    day = (now + timedelta(hours=8)).date()
    stamp = int(now.replace(tzinfo=UTC).timestamp() * 1000)
    records = [
        {
            "id": f"old-{i}",
            "type": "task",
            "title": f"旧任务{i}精读长难句并整理语法笔记",
            "dueDate": (day - timedelta(days=1)).isoformat(),
            "done": 0,
            "estimatedMin": 45,
        }
        for i in range(25)
    ]
    records += [
        {
            "id": "today-open",
            "type": "task",
            "title": "今天待办高数",
            "dueDate": day.isoformat(),
            "done": 0,
        },
        {"id": "today-done", "type": "task", "title": "今天成果英语", "done": 1, "doneAt": stamp},
    ]
    push(client, friend, records)
    with client.app.state.session_factory() as db:
        result = account_context(db, me(client, friend), 1200)
    assert result["tasks"]["pending"][0]["title"] == "今天待办高数"
    assert result["tasks"]["completed"][0]["title"] == "今天成果英语"
    assert (
        result["task_counts"]["today_pending"] == 1
        and result["task_counts"]["today_completed"] == 1
    )
    assert len(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode()) <= 1040


def test_import_maps_own_subjects_applies_confirmed_edits_and_rejects_changed_replay(
    client, history_owner
):
    push(
        client,
        history_owner,
        [{"id": "my-math", "type": "subject", "name": "数学二", "archived": 0}],
    )
    tasks = [
        {"title": "数学训练", "subject_id": "数学二", "estimated_min": 30},
        {"title": "其他训练", "subject_id": "not-my-subject", "estimated_min": 20},
    ]
    content = "```yanshi_tasks\n" + json.dumps({"tasks": tasks}, ensure_ascii=False) + "\n```"
    cid, mid = historical_reply(client, history_owner, content, scene="plan")
    saved = client.get(f"/api/v1/ai/conversations/{cid}", headers=history_owner).json()["data"]
    assert saved["scene"] == "plan"
    path = f"/api/v1/ai/messages/{mid}/import-tasks"
    payload = {
        "confirmed": True,
        "selected": [0, 1],
        "edits": [
            {
                "index": 0,
                "title": "修正后的训练",
                "subject_id": "数学二",
                "estimated_min": 40,
                "due_date": "2030-01-01",
                "accept_criteria": "独立完成10题",
            }
        ],
    }
    result = client.post(path, headers=history_owner, json=payload)
    assert result.status_code == 200, result.text
    assert (
        client.post(path, headers=history_owner, json=payload).json()["data"]
        == result.json()["data"]
    )
    changed = {**payload, "edits": [{**payload["edits"][0], "title": "不应二次修改"}]}
    assert client.post(path, headers=history_owner, json=changed).status_code == 409
    with client.app.state.session_factory() as db:
        rows = [
            json.loads(db.get(LearningRecord, (me(client, history_owner), rid)).body)
            for rid in result.json()["data"]["task_ids"]
        ]
    assert (
        rows[0]["subjectId"] == "my-math"
        and rows[0]["title"] == "修正后的训练"
        and rows[0]["estimatedMin"] == 40
    )
    assert rows[1]["subjectId"] == "other"
