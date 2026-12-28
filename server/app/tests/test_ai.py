"""AI route tests at the authorization boundary. No supplier network calls."""

import json
from importlib import import_module
from types import SimpleNamespace

import pytest

from app.tests.conftest import login

ADMIN = {"email": "admin@test.com", "password": "Admin2028"}


def h(token):
    return {"Authorization": "Bearer " + token}


@pytest.fixture
def friend(client, monkeypatch):
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    client.post(
        "/api/v1/admin/members",
        headers=ah,
        json={"email": "ai1@test.com", "nickname": "AI同学", "password": "Friend2028"},
    )
    # 新基线：AI 需要 VIP 或审批授权；测试给该成员开通 VIP
    members = client.get("/api/v1/admin/members", headers=ah).json()["data"]
    uid = next(x["id"] for x in members if x["email"] == "ai1@test.com")
    r = client.put(
        f"/api/v1/admin/members/{uid}",
        headers=ah,
        json={"vip_action": "grant", "vip_days": 30, "note": "测试开通 VIP"},
    )
    assert r.status_code == 200, r.text
    owner = h(login(client, "ai1@test.com", "Friend2028")["access_token"])
    from app.tests.conftest import join_friend_room

    join_friend_room(client, ah, owner)
    return owner


def authorize_test_model(
    monkeypatch,
    *,
    images=False,
    tools=False,
    provider="openai_compatible",
    base_url="https://provider.example/v1",
    model="test-model",
):
    """Exercise execution after authorization without opening the production billing gate."""
    target = SimpleNamespace(
        provider=provider,
        base_url=base_url,
        api_key="fixture-platform-key",
        model=model,
        supports_images=images,
        supports_tools=tools,
    )
    reservations = {}

    def reserve(*, run_id):
        assert run_id not in reservations
        reservations[run_id] = None

        def finish(*, state, result=None):
            assert reservations[run_id] is None
            reservations[run_id] = (state, result)

        return SimpleNamespace(finish=finish)

    def authorize(db, user, selection, required):
        return SimpleNamespace(target=target, reserve=reserve)

    monkeypatch.setattr("app.modules.ai.routes.ai.authorize_platform", authorize)
    # The combined test app installs a second gate as a router dependency.
    try:
        gateway = import_module("app.modules.ai.services.ai_gateway")
    except ModuleNotFoundError as error:
        if error.name != "app.modules.ai.services.ai_gateway":
            raise
    else:
        monkeypatch.setattr(gateway, "require_user_settlement", lambda: None)
    return reservations


@pytest.fixture
def fake_ark(monkeypatch):
    captured = {}

    async def fake_call(base, key, model, messages, max_tokens):
        captured["messages"] = messages
        captured["model"] = model
        return {"content": "模拟回复：" + messages[-1]["content"]}

    import app.modules.ai.services.ai as svc

    monkeypatch.setattr(svc, "call_openai", fake_call)
    return captured


def test_chat_without_conversation(client, friend, fake_ark, monkeypatch):
    authorize_test_model(monkeypatch)
    r = client.post(
        "/api/v1/ai/chat",
        headers=friend,
        json={"scene": "kaoyan", "content": "讲一下极限的定义"},
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["reply"].startswith("模拟回复")
    assert "conversation_id" not in data
    # system 人设已带上
    assert fake_ark["messages"][0]["role"] == "system"
    assert "考研" in fake_ark["messages"][0]["content"]


def test_conversation_history_and_lifecycle(client, friend, fake_ark, monkeypatch):
    authorize_test_model(monkeypatch)
    # 建会话
    c = client.post(
        "/api/v1/ai/conversations",
        headers=friend,
        json={"title": "数学答疑", "scene": "kaoyan"},
    )
    assert c.status_code == 200, c.text
    cid = c.json()["data"]["id"]

    # 两轮对话
    for q in ("第一题", "第二题"):
        r = client.post(
            "/api/v1/ai/chat",
            headers=friend,
            json={"conversation_id": cid, "content": q},
        )
        assert r.status_code == 200, r.text
        assert r.json()["data"]["conversation_id"] == cid

    # 第二轮应带历史（system + 上一轮 user/assistant + 本轮 user）
    assert len(fake_ark["messages"]) == 4  # system + 一轮历史 + 当前消息，缺省无学习摘要

    detail = client.get(f"/api/v1/ai/conversations/{cid}", headers=friend).json()["data"]
    assert len(detail["messages"]) == 4
    assert detail["messages"][0]["role"] == "user"
    assert detail["messages"][1]["role"] == "assistant"
    assert detail["title"] == "数学答疑"

    # 改标题
    assert (
        client.put(
            f"/api/v1/ai/conversations/{cid}",
            headers=friend,
            json={"title": "高数专题"},
        ).status_code
        == 200
    )
    # 删除
    assert client.delete(f"/api/v1/ai/conversations/{cid}", headers=friend).status_code == 200
    assert client.get(f"/api/v1/ai/conversations/{cid}", headers=friend).status_code == 404


def test_cannot_access_other_conversation(client, friend, fake_ark):
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    c = client.post("/api/v1/ai/conversations", headers=friend, json={"title": "我的"})
    cid = c.json()["data"]["id"]
    # 管理员也不能看别人的会话（隔离）
    assert client.get(f"/api/v1/ai/conversations/{cid}", headers=ah).status_code == 404


def test_platform_generation_fails_closed_with_or_without_model(client, friend):
    assert client.delete("/api/v1/ai/key", headers=friend).status_code == 200
    for fields in ({}, {"model_mode": "manual", "model_id": "platform-model"}):
        response = client.post("/api/v1/ai/chat", headers=friend, json={"content": "hi", **fields})
        assert (response.status_code, response.json()["code"]) == (409, 40920)


def test_chat_stream_sse(client, friend, monkeypatch):
    """流式对话：逐段 delta + 结束事件，并落库到会话。"""

    authorize_test_model(monkeypatch)

    async def fake_stream(base, key, model, messages, max_tokens):
        for part in ("流式", "回复"):
            yield {"delta": part}
        yield {"usage": {"prompt_tokens": 3, "completion_tokens": 2}, "latency_ms": 12}

    import app.modules.ai.services.ai as svc

    monkeypatch.setattr(svc, "stream_openai", fake_stream)

    cid = client.post(
        "/api/v1/ai/conversations", headers=friend, json={"title": "流式测试"}
    ).json()["data"]["id"]
    with client.stream(
        "POST",
        "/api/v1/ai/chat/stream",
        headers=friend,
        json={"conversation_id": cid, "content": "你好"},
    ) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        body = "".join(r.iter_text())

    events = [json.loads(line[5:]) for line in body.splitlines() if line.startswith("data:")]
    assert [e["text"] for e in events if e["type"] == "delta"] == ["流式", "回复"]
    done = events[-1]
    assert done["type"] == "done"
    assert done["reply"] == "流式回复"
    assert done["conversation_id"] == cid
    assert done["prompt_tokens"] == 3

    detail = client.get(f"/api/v1/ai/conversations/{cid}", headers=friend).json()["data"]
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][-1]["content"] == "流式回复"


def test_scenes(client, friend):
    rows = client.get("/api/v1/ai/scenes", headers=friend).json()["data"]
    keys = {s["key"] for s in rows}
    assert keys == {"general", "kaoyan", "essay", "plan", "review", "interview"}
