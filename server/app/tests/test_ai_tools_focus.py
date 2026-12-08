"""AI 专注方案草稿（product-v1 第二批）：suggest_focus 工具只出草稿、不计时、不写库。

- 模型调 suggest_focus 只返回一份专注方案草稿；前往专注页与开始计时
  都由用户在前端确认/手动点，后端绝不代劳。
- 草稿随消息落库（tool_trace.draft_focus），历史重读可见；流式与非流式
  两路都带 suggested_focus。
- 全部用 mock 模型（ai_agent.model_step），不打真实网络，不用真实模型 Key。
"""

import asyncio

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.models import LearningRecord, User
from app.services import ai_agent
from app.tests.test_ai import friend  # noqa: F401  (复用已登录的成员 fixture)
from app.tests.test_ai import authorize_test_model
from app.tests.test_ai_tools_p3a import fake_model_step, tool_call


def friend_id(client):
    with client.app.state.session_factory() as db:
        return db.scalar(select(User.id).where(User.email == "ai1@test.com"))


def session_count(client, uid):
    with client.app.state.session_factory() as db:
        return db.scalar(select(LearningRecord.id).where(LearningRecord.user_id == uid)) is not None


def test_suggest_focus_tool_validates_and_returns_draft_only(client, friend):
    result = asyncio.run(
        ai_agent.execute_tool(
            "suggest_focus",
            {"subject": "数学", "duration_min": 25, "mode": "timer", "content": "高数第三章"},
            None,
            None,
            1,
            False,
        )
    )
    assert result["draft_focus"] == {
        "subject": "数学",
        "duration_min": 25,
        "mode": "timer",
        "content": "高数第三章",
    }
    uid = friend_id(client)
    assert session_count(client, uid) is False
    for bad in (
        {"subject": "数学", "duration_min": 0},
        {"subject": "数学", "duration_min": 300},
        {"subject": "数学", "duration_min": 25, "mode": "bogus"},
        {"subject": "", "duration_min": 25},
    ):
        with pytest.raises(ValidationError):
            asyncio.run(ai_agent.execute_tool("suggest_focus", bad, None, None, 1, False))


def test_chat_suggest_focus_end_to_end(client, friend, monkeypatch):
    authorize_test_model(monkeypatch, tools=True)
    client.app.state.settings.ai_tools_enabled = True
    fake_model_step(
        monkeypatch,
        [
            [
                tool_call(
                    "c1",
                    "suggest_focus",
                    {
                        "subject": "数学",
                        "duration_min": 25,
                        "mode": "timer",
                        "content": "高数第三章",
                    },
                ),
            ]
        ],
        final="方案已备好，确认后前往专注页开始。",
    )
    uid = friend_id(client)
    cid = client.post("/api/v1/ai/conversations", headers=friend, json={}).json()["data"]["id"]
    result = client.post(
        "/api/v1/ai/chat",
        headers=friend,
        json={
            "content": "我想学 25 分钟数学",
            "conversation_id": cid,
            "use_tools": True,
            "use_learning_records": True,
        },
    )
    assert result.status_code == 200, result.text
    data = result.json()["data"]
    assert data["suggested_focus"] == {
        "subject": "数学",
        "duration_min": 25,
        "mode": "timer",
        "content": "高数第三章",
    }
    assert [t["name"] for t in data["tools"]] == ["suggest_focus"]
    assert data["tools"][0]["status"] == "done"
    # 草稿只是草稿：没有产生任何专注记录，也没有开始计时。
    assert session_count(client, uid) is False
    # 历史重读仍可见草稿。
    messages = client.get(f"/api/v1/ai/conversations/{cid}", headers=friend).json()["data"][
        "messages"
    ]
    assert messages[-1]["draft_focus"] == data["suggested_focus"]


def test_chat_stream_suggest_focus(client, friend, monkeypatch):
    authorize_test_model(monkeypatch, tools=True)
    client.app.state.settings.ai_tools_enabled = True
    fake_model_step(
        monkeypatch,
        [
            [
                tool_call("c1", "suggest_focus", {"subject": "英语", "duration_min": 45}),
            ]
        ],
        final="方案已备好。",
    )
    cid = client.post("/api/v1/ai/conversations", headers=friend, json={}).json()["data"]["id"]
    with client.stream(
        "POST",
        "/api/v1/ai/chat/stream",
        headers=friend,
        json={
            "content": "学 45 分钟英语",
            "conversation_id": cid,
            "use_tools": True,
            "use_learning_records": True,
        },
    ) as r:
        assert r.status_code == 200, r.text
        body = "".join(r.iter_text())
    import json

    events = [json.loads(line[5:]) for line in body.splitlines() if line.startswith("data:")]
    done = events[-1]
    assert done["type"] == "done"
    assert done["suggested_focus"] == {
        "subject": "英语",
        "duration_min": 45,
        "mode": "timer",
        "content": "",
    }
