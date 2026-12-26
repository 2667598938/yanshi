"""P3-b 任务创建工具化：create_tasks 只写待确认草稿，不直接落库；
导入复用 import-tasks 整批确认 + undo-tasks 撤销；yanshi_tasks 代码块
路线保留作降级。

全部用 mock 模型（ai_agent.model_step），不打真实网络，不用真实模型 Key。"""

import asyncio
import json

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.config import Settings
from app.errors import ApiError
from app.models import LearningRecord
from app.modules.ai.services import ai_agent
from app.tests.conftest import login
from app.tests.test_ai import (
    authorize_test_model,
    friend,
)
from app.tests.test_ai_tools_p3a import fake_model_step, tool_call


def ai_task_count(client):
    with client.app.state.session_factory() as db:
        return db.scalar(
            select(func.count())
            .select_from(LearningRecord)
            .where(LearningRecord.id.like("ai-task-%"), LearningRecord.deleted == 0)
        )


def ai_task_rows(client):
    with client.app.state.session_factory() as db:
        return db.scalars(select(LearningRecord).where(LearningRecord.id.like("ai-task-%"))).all()


def chat_with_tools(client, friend, monkeypatch, calls, final):
    authorize_test_model(monkeypatch, tools=True)
    client.app.state.settings.ai_tools_enabled = True
    client.app.state.settings.brave_search_api_key = ""
    fake_model_step(monkeypatch, calls, final=final)
    cid = client.post("/api/v1/ai/conversations", headers=friend, json={}).json()["data"]["id"]
    result = client.post(
        "/api/v1/ai/chat",
        headers=friend,
        json={
            "content": "帮我排明天的复习任务",
            "conversation_id": cid,
            "use_tools": True,
            "use_learning_records": True,
        },
    )
    assert result.status_code == 200, result.text
    return cid, result.json()["data"]


DRAFT = [
    {
        "title": "背单词",
        "estimated_min": 30,
        "subject_id": "other",
        "due_date": "2030-01-02",
        "accept_criteria": "背50个",
    },
    {"title": "做数学", "estimated_min": 45},
]


def test_create_tasks_drafts_without_writing_then_confirm_imports_and_undoes(
    client, friend, monkeypatch
):
    cid, data = chat_with_tools(
        client,
        friend,
        monkeypatch,
        [[tool_call("c1", "create_tasks", {"tasks": DRAFT})]],
        final="已生成2项任务草稿，请预览确认后导入。",
    )
    assert data["reply"] == "已生成2项任务草稿，请预览确认后导入。"
    assert [t["name"] for t in data["tools"]] == ["create_tasks"]
    assert all(t["status"] == "done" for t in data["tools"])
    assert data["draft_tasks"] == [
        {
            "title": "背单词",
            "estimated_min": 30,
            "subject_id": "other",
            "due_date": "2030-01-02",
            "accept_criteria": "背50个",
        },
        {
            "title": "做数学",
            "estimated_min": 45,
            "subject_id": "other",
            "due_date": "",
            "accept_criteria": "",
        },
    ]
    assert data["suggested_tasks"] == data["draft_tasks"]
    assert data["task_source"] == "tool"
    # 关键安全规则：确认前任务表无新增
    assert ai_task_count(client) == 0
    mid = data["message_id"]
    messages = client.get(f"/api/v1/ai/conversations/{cid}", headers=friend).json()["data"][
        "messages"
    ]
    assert messages[-1]["draft_tasks"] == data["draft_tasks"]
    assert messages[-1]["task_source"] == "tool"
    assert messages[-1]["task_import"]["state"] == "not_imported"
    # 未确认不落库
    assert (
        client.post(
            f"/api/v1/ai/messages/{mid}/import-tasks", headers=friend, json={"confirmed": False}
        ).status_code
        == 400
    )
    assert ai_task_count(client) == 0
    # 整批一次确认后落库
    result = client.post(
        f"/api/v1/ai/messages/{mid}/import-tasks", headers=friend, json={"confirmed": True}
    )
    assert result.status_code == 200, result.text
    assert result.json()["data"]["imported_count"] == 2
    assert ai_task_count(client) == 2
    rows = {json.loads(r.body)["title"] for r in ai_task_rows(client)}
    assert rows == {"背单词", "做数学"}
    # 一键撤销（复用 undo-tasks）
    undone = client.post(
        f"/api/v1/ai/messages/{mid}/undo-tasks", headers=friend, json={"confirmed": True}
    )
    assert undone.status_code == 200, undone.text
    assert undone.json()["data"]["state"] == "undone"
    assert ai_task_count(client) == 0
    assert all(r.deleted == 1 for r in ai_task_rows(client))


@pytest.mark.parametrize(
    "bad_tasks",
    [
        [{"title": "坏分钟", "estimated_min": -1}],
        [{"title": "", "estimated_min": 30}],
        [{"title": "超长", "estimated_min": 1441}],
        [{"title": "坏日期", "due_date": "2030-13-01"}],
        [{"title": "多余字段", "estimated_min": 30, "unknown": "x"}],
        [{"title": f"第{i}项", "estimated_min": 10} for i in range(31)],
        [],
    ],
)
def test_create_tasks_invalid_args_rejected_without_draft_or_write(
    client, friend, monkeypatch, bad_tasks
):
    _cid, data = chat_with_tools(
        client,
        friend,
        monkeypatch,
        [[tool_call("c1", "create_tasks", {"tasks": bad_tasks})]],
        final="参数不对，请重新生成。",
    )
    assert data["tools"] == [
        {"name": "create_tasks", "arguments": {"tasks": bad_tasks}, "status": "failed"}
    ]
    assert data["draft_tasks"] == []
    assert data["suggested_tasks"] == []
    assert data["task_source"] == "none"
    assert ai_task_count(client) == 0


def test_execute_tool_create_tasks_validates_and_never_touches_db():
    settings = Settings(_env_file=None)
    result = asyncio.run(
        ai_agent.execute_tool("create_tasks", {"tasks": DRAFT}, None, settings, 1, False)
    )
    assert result["draft_tasks"][0]["title"] == "背单词"
    assert result["draft_tasks"][1]["estimated_min"] == 45
    assert "未写入" in result["notice"]
    with pytest.raises(ValidationError):
        asyncio.run(
            ai_agent.execute_tool(
                "create_tasks",
                {"tasks": [{"title": "x", "estimated_min": -5}]},
                None,
                settings,
                1,
                False,
            )
        )


def test_create_tasks_counts_toward_call_limit(monkeypatch):
    settings = Settings(_env_file=None)

    async def always_create(base, key, payload):
        return (
            {
                "content": None,
                "tool_calls": [
                    tool_call(f"c{i}", "create_tasks", {"tasks": DRAFT}) for i in range(7)
                ],
            },
            {"prompt_tokens": 1, "completion_tokens": 1},
        )

    monkeypatch.setattr("app.modules.ai.services.ai_agent.model_step", always_create)
    with pytest.raises(ApiError, match="工具调用上限"):
        asyncio.run(
            ai_agent.run_agent(
                "https://provider.example/v1",
                "mock-key",
                "test-model",
                [{"role": "user", "content": "hi"}],
                None,
                settings,
                1,
            )
        )


def test_code_block_fallback_still_works_with_tools(client, friend, monkeypatch):
    block = (
        '计划如下。\n```yanshi_tasks\n{"tasks":[{"title":"代码块任务","estimated_min":20}]}\n```'
    )
    _cid, data = chat_with_tools(client, friend, monkeypatch, [], final=block)
    assert data["tools"] == []
    assert data["draft_tasks"] == []
    assert data["suggested_tasks"] == [
        {
            "title": "代码块任务",
            "estimated_min": 20,
            "subject_id": "other",
            "due_date": "",
            "accept_criteria": "",
        }
    ]
    assert data["task_source"] == "code_block"
    assert ai_task_count(client) == 0
    mid = data["message_id"]
    result = client.post(
        f"/api/v1/ai/messages/{mid}/import-tasks", headers=friend, json={"confirmed": True}
    )
    assert result.status_code == 200, result.text
    assert result.json()["data"]["imported_count"] == 1
    assert ai_task_count(client) == 1
    undone = client.post(
        f"/api/v1/ai/messages/{mid}/undo-tasks", headers=friend, json={"confirmed": True}
    )
    assert undone.json()["data"]["state"] == "undone"
    assert ai_task_count(client) == 0


def test_tool_draft_wins_when_both_tool_and_code_block_present(client, friend, monkeypatch):
    block = (
        '计划如下。\n```yanshi_tasks\n{"tasks":[{"title":"代码块任务","estimated_min":20}]}\n```'
    )
    _cid, data = chat_with_tools(
        client,
        friend,
        monkeypatch,
        [[tool_call("c1", "create_tasks", {"tasks": DRAFT})]],
        final=block,
    )
    assert data["task_source"] == "tool"
    assert [t["title"] for t in data["suggested_tasks"]] == ["背单词", "做数学"]
    mid = data["message_id"]
    result = client.post(
        f"/api/v1/ai/messages/{mid}/import-tasks", headers=friend, json={"confirmed": True}
    )
    assert result.json()["data"]["imported_count"] == 2
    rows = {json.loads(r.body)["title"] for r in ai_task_rows(client)}
    assert rows == {"背单词", "做数学"}


def test_stream_done_event_carries_draft_tasks(client, friend, monkeypatch):
    authorize_test_model(monkeypatch, tools=True)
    client.app.state.settings.ai_tools_enabled = True
    fake_model_step(
        monkeypatch,
        [[tool_call("c1", "create_tasks", {"tasks": DRAFT})]],
        final="已生成2项任务草稿。",
    )
    cid = client.post("/api/v1/ai/conversations", headers=friend, json={}).json()["data"]["id"]
    with client.stream(
        "POST",
        "/api/v1/ai/chat/stream",
        headers=friend,
        json={
            "content": "排任务",
            "conversation_id": cid,
            "use_tools": True,
            "use_learning_records": True,
        },
    ) as r:
        assert r.status_code == 200, r.text
        body = "".join(r.iter_text())
    events = [json.loads(line[5:]) for line in body.splitlines() if line.startswith("data:")]
    done = events[-1]
    assert done["type"] == "done"
    assert len(done["draft_tasks"]) == 2
    assert done["task_source"] == "tool"
    assert [t["name"] for t in done["tools"]] == ["create_tasks"]
    assert ai_task_count(client) == 0
    messages = client.get(f"/api/v1/ai/conversations/{cid}", headers=friend).json()["data"][
        "messages"
    ]
    assert messages[-1]["task_source"] == "tool"
    assert len(messages[-1]["draft_tasks"]) == 2
