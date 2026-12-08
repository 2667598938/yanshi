from app.models import UserAIKey
from app.tests.test_ai import authorize_test_model, friend
from app.services.ai_stream import StreamInterrupted
import asyncio
import pytest
from starlette.requests import Request
from app.models import User, AIConversation
from app.routers.ai import ChatRequest
from app.routers.ai import chat_stream


def test_legacy_credential_cannot_be_read_or_updated_but_owner_can_delete(client, friend):
    uid = client.get("/api/v1/auth/me", headers=friend).json()["data"]["id"]
    with client.app.state.session_factory() as db:
        db.add(
            UserAIKey(
                user_id=uid,
                provider="deepseek",
                base_url="https://example.com/v1",
                model="legacy-model",
                key_cipher="historical-cipher",
                key_mask="historical-mask",
            )
        )
        db.commit()
    for payload in ({"model": "other-model"}, {"api_key": "replacement"}, {"provider": "openai"}):
        assert client.put("/api/v1/ai/key", headers=friend, json=payload).status_code == 403
    key = client.get("/api/v1/ai/key", headers=friend)
    assert key.json()["data"]["configured"] is False
    assert "historical-" not in key.text
    assert client.delete("/api/v1/ai/key", headers=friend).status_code == 200
    with client.app.state.session_factory() as db:
        assert db.get(UserAIKey, uid) is None


def test_partial_stream_survives_reopening_history_but_cannot_import_tasks(
    client, friend, monkeypatch
):
    authorize_test_model(monkeypatch)
    partial = (
        '先复习数学。\n```yanshi_tasks\n{"tasks":[{"title":"复习数学","estimated_min":30}]}\n```'
    )

    async def interrupted(base, key, model, messages, max_tokens):
        yield {"delta": partial}
        raise StreamInterrupted("供应商中途断开")

    monkeypatch.setattr("app.services.ai.stream_openai", interrupted)
    cid = client.post("/api/v1/ai/conversations", headers=friend, json={}).json()["data"]["id"]
    response = client.post(
        "/api/v1/ai/chat/stream",
        headers=friend,
        json={"conversation_id": cid, "content": "安排明天计划"},
    )
    assert response.status_code == 200 and '"type": "error"' in response.text
    messages = client.get(f"/api/v1/ai/conversations/{cid}", headers=friend).json()["data"][
        "messages"
    ]
    assert messages[-1]["role"] == "assistant"
    assert messages[-1]["content"] == partial
    assert messages[-1]["interrupted"] is True and messages[-1]["failed"] is True
    assert messages[-1]["suggested_tasks"] == []
    assert (
        client.post(
            f"/api/v1/ai/messages/{messages[-1]['id']}/import-tasks",
            headers=friend,
            json={"confirmed": True},
        ).status_code
        == 400
    )


def test_disconnected_stream_preserves_partial_and_releases_conversation(
    client, friend, monkeypatch
):
    authorize_test_model(monkeypatch)

    async def cancelled(base, key, model, messages, max_tokens):
        yield {"delta": "已经读到的推导过程"}
        raise asyncio.CancelledError()

    monkeypatch.setattr("app.services.ai.stream_openai", cancelled)
    uid = client.get("/api/v1/auth/me", headers=friend).json()["data"]["id"]
    cid = client.post("/api/v1/ai/conversations", headers=friend, json={}).json()["data"]["id"]

    async def consume():
        with client.app.state.session_factory() as db:
            request = Request(
                {"type": "http", "app": client.app, "headers": [], "client": ("testclient", 0)}
            )
            response = await chat_stream(
                ChatRequest(conversation_id=cid, content="请讲解"), request, db.get(User, uid), db
            )
            iterator = response.body_iterator
            assert "waiting_first_token" in await anext(iterator)
            assert "delta" in await anext(iterator)
            with pytest.raises(asyncio.CancelledError):
                await anext(iterator)

    asyncio.run(consume())
    messages = client.get(f"/api/v1/ai/conversations/{cid}", headers=friend).json()["data"][
        "messages"
    ]
    assert messages[-1]["content"] == "已经读到的推导过程"
    assert messages[-1]["state"] == "interrupted"
    assert messages[-1]["aborted"] is False
    with client.app.state.session_factory() as db:
        assert db.get(AIConversation, cid).busy_until is None
