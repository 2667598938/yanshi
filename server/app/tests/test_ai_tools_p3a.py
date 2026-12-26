"""P3-a 开闸只读工具：/enabled 真实值、run_agent 接线、只开 current_time 与
learning_summary、search_web 无 Brave Key 不开、上限（3 轮/6 次/120 秒）不变。

全部用 mock 模型（ai_agent.model_step / ai_agent.search_web），不打真实网络，
不用真实模型 Key。"""

import asyncio
import json

import pytest

from app.config import Settings
from app.errors import ApiError
from app.modules.ai.services import ai_agent
from app.tests.test_ai import authorize_test_model, friend


def tool_call(call_id, name, arguments):
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }


def fake_model_step(monkeypatch, calls, final="已查到结果"):
    """calls: 每轮返回的 tool_calls 列表；耗尽后返回 final 文本。返回捕获的 payload 列表。"""
    captured = []
    state = {"n": 0}

    async def fake(base, key, payload):
        captured.append(payload)
        n = state["n"]
        state["n"] += 1
        if n < len(calls):
            return (
                {"content": None, "tool_calls": calls[n]},
                {"prompt_tokens": 5, "completion_tokens": 2},
            )
        return ({"content": final, "tool_calls": []}, {"prompt_tokens": 5, "completion_tokens": 3})

    monkeypatch.setattr("app.modules.ai.services.ai_agent.model_step", fake)
    return captured


def sse_events(body):
    return [json.loads(line[5:]) for line in body.splitlines() if line.startswith("data:")]


def test_enabled_reports_real_values(client, friend):
    client.app.state.settings.ai_tools_enabled = True
    client.app.state.settings.brave_search_api_key = ""
    data = client.get("/api/v1/ai/enabled", headers=friend).json()["data"]
    assert data["tools"] is True
    assert data["v1_readonly"] is False
    assert data["model_tools"] is False
    assert data["chat_available"] is False
    assert data["search"] is False  # 无 Brave Key：搜索不开
    client.app.state.settings.brave_search_api_key = "mock-brave-key"
    assert client.get("/api/v1/ai/enabled", headers=friend).json()["data"]["search"] is True


def test_use_tools_no_longer_403_and_executes_readonly_tools(client, friend, monkeypatch):
    reservations = authorize_test_model(monkeypatch, tools=True)
    client.app.state.settings.ai_tools_enabled = True
    client.app.state.settings.brave_search_api_key = ""
    captured = fake_model_step(
        monkeypatch,
        [
            [
                tool_call("c1", "current_time", {}),
                tool_call("c2", "learning_summary", {"days": 7}),
            ]
        ],
        final="现在是北京时间，近7天专注0秒。",
    )
    cid = client.post("/api/v1/ai/conversations", headers=friend, json={}).json()["data"]["id"]
    result = client.post(
        "/api/v1/ai/chat",
        headers=friend,
        json={
            "content": "现在几点？我最近学了多少？",
            "conversation_id": cid,
            "use_tools": True,
            "use_learning_records": True,
        },
    )
    assert result.status_code == 200, result.text
    data = result.json()["data"]
    assert data["reply"] == "现在是北京时间，近7天专注0秒。"
    assert [t["name"] for t in data["tools"]] == ["current_time", "learning_summary"]
    assert all(t["status"] == "done" for t in data["tools"])
    # 工具结果真的进了下一轮模型请求（不是只记了个名字）
    tool_messages = [m for m in captured[1]["messages"] if m.get("role") == "tool"]
    assert len(tool_messages) == 2
    assert "focus_seconds" in tool_messages[1]["content"]
    assert "beijing_time" in tool_messages[0]["content"]
    # tool_trace 落库：重读会话能看到工具调用记录
    messages = client.get(f"/api/v1/ai/conversations/{cid}", headers=friend).json()["data"][
        "messages"
    ]
    assert [t["name"] for t in messages[-1]["tools"]] == ["current_time", "learning_summary"]
    assert len(reservations) == 1
    assert next(iter(reservations.values()))[0] == "succeeded"


def test_chat_stream_with_tools_executes_tools(client, friend, monkeypatch):
    authorize_test_model(monkeypatch, tools=True)
    client.app.state.settings.ai_tools_enabled = True
    fake_model_step(monkeypatch, [[tool_call("c1", "current_time", {})]], final="现在是北京时间。")
    cid = client.post("/api/v1/ai/conversations", headers=friend, json={}).json()["data"]["id"]
    with client.stream(
        "POST",
        "/api/v1/ai/chat/stream",
        headers=friend,
        json={
            "content": "现在几点？",
            "conversation_id": cid,
            "use_tools": True,
            "use_learning_records": True,
        },
    ) as r:
        assert r.status_code == 200, r.text
        assert r.headers["content-type"].startswith("text/event-stream")
        body = "".join(r.iter_text())
    events = sse_events(body)
    done = events[-1]
    assert done["type"] == "done"
    assert done["reply"] == "现在是北京时间。"
    assert [t["name"] for t in done["tools"]] == ["current_time"]
    assert done["tools"][0]["status"] == "done"
    messages = client.get(f"/api/v1/ai/conversations/{cid}", headers=friend).json()["data"][
        "messages"
    ]
    assert messages[-1]["content"] == "现在是北京时间。"
    assert [t["name"] for t in messages[-1]["tools"]] == ["current_time"]


def test_use_search_without_brave_key_rejected_and_explained(client, friend, monkeypatch):
    authorize_test_model(monkeypatch)
    client.app.state.settings.ai_tools_enabled = True
    client.app.state.settings.brave_search_api_key = ""
    assert client.get("/api/v1/ai/enabled", headers=friend).json()["data"]["search"] is False
    result = client.post(
        "/api/v1/ai/chat", headers=friend, json={"content": "搜一下考研时间", "use_search": True}
    )
    assert result.status_code == 503, result.text
    assert "搜索" in result.json()["message"]
    assert client.get("/api/v1/ai/usage", headers=friend).json()["data"]["requests"] == 0


def test_search_uses_current_question_and_only_cites_fetched_pages(client, friend, monkeypatch):
    authorize_test_model(monkeypatch)
    client.app.state.settings.brave_search_api_key = "synthetic-brave-config"

    async def search(settings, query):
        assert query == "搜一下考研时间"
        return {
            "results": [
                {"title": "official", "url": "https://example.com/exam", "snippet": "time"},
                {"title": "unavailable", "url": "https://example.com/no-page", "snippet": "old"},
            ]
        }

    async def fetch(url):
        return "公开网页包含考试日期。" if url.endswith("/exam") else ""

    async def answer(base, key, model, messages, max_tokens):
        prompt = repr(messages)
        assert "公开网页包含考试日期。" in prompt
        assert "https://example.com/no-page" not in prompt
        assert "本人账号数据摘要" not in prompt
        return {"content": "据公开网页，考试日期见原文。"}

    monkeypatch.setattr("app.modules.ai.services.ai_search.search_web", search)
    monkeypatch.setattr("app.modules.ai.services.ai_search.fetch_public_page", fetch)
    monkeypatch.setattr("app.modules.ai.services.ai.call_openai", answer)
    result = client.post(
        "/api/v1/ai/chat", headers=friend, json={"content": "搜一下考研时间", "use_search": True}
    )
    assert result.status_code == 200, result.text
    assert result.json()["data"]["sources"] == [
        {"title": "official", "url": "https://example.com/exam"}
    ]


def test_tools_require_model_supports_tools(client, friend, monkeypatch):
    authorize_test_model(monkeypatch, tools=False)
    client.app.state.settings.ai_tools_enabled = True
    result = client.post(
        "/api/v1/ai/chat",
        headers=friend,
        json={"content": "现在几点？", "use_tools": True, "use_learning_records": True},
    )
    assert result.status_code == 400, result.text
    assert "工具" in result.json()["message"]


def test_agent_round_and_call_limits_unchanged(monkeypatch):
    settings = Settings(_env_file=None)

    async def always_tool(base, key, payload):
        return (
            {"content": None, "tool_calls": [tool_call("c1", "current_time", {})]},
            {"prompt_tokens": 1, "completion_tokens": 1},
        )

    monkeypatch.setattr("app.modules.ai.services.ai_agent.model_step", always_tool)
    # 3 轮都只调工具：第 3 轮（round_index==2）触发上限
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

    async def too_many(base, key, payload):
        return (
            {
                "content": None,
                "tool_calls": [tool_call(f"c{i}", "current_time", {}) for i in range(7)],
            },
            {"prompt_tokens": 1, "completion_tokens": 1},
        )

    monkeypatch.setattr("app.modules.ai.services.ai_agent.model_step", too_many)
    # 单轮 7 次调用超过 6 次上限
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


def test_agent_timeout_limit_still_120_seconds(monkeypatch):
    import asyncio as asyncio_module

    seen = {}
    real_timeout = asyncio_module.timeout

    def recording_timeout(value):
        seen["seconds"] = value
        return real_timeout(value)

    monkeypatch.setattr(asyncio_module, "timeout", recording_timeout)
    monkeypatch.setattr("app.modules.ai.services.ai_agent.model_step", lambda base, key, payload: _final())
    settings = Settings(_env_file=None)
    result = asyncio.run(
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
    assert result["content"] == "ok"
    assert seen["seconds"] == 120


async def _final():
    return ({"content": "ok", "tool_calls": []}, {"prompt_tokens": 1, "completion_tokens": 1})
