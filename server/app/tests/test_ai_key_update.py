import asyncio

import pytest
from starlette.requests import Request

from app.models import AIConversation, AIModelCache, Audit, User, UserAIKey
from app.routers.ai import ChatRequest, chat_stream
from app.services.ai_stream import StreamInterrupted
from app.tests.test_ai import authorize_test_model, friend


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
        db.add(AIModelCache(user_id=uid, cache_key="historical-cache"))
        db.commit()
    for payload in ({"model": "other-model"}, {"api_key": "replacement"}, {"provider": "openai"}):
        assert client.put("/api/v1/ai/key", headers=friend, json=payload).status_code == 403
    key = client.get("/api/v1/ai/key", headers=friend)
    assert key.json()["data"]["configured"] is False
    assert "historical-" not in key.text
    assert key.json()["data"]["legacy_status"] == "retired"
    assert (
        client.delete("/api/v1/ai/key", headers=friend).json()["data"]["legacy_status"] == "absent"
    )
    assert client.delete("/api/v1/ai/key", headers=friend).status_code == 200
    with client.app.state.session_factory() as db:
        assert db.get(UserAIKey, uid) is None
        assert db.get(AIModelCache, "historical-cache") is None
        assert db.query(Audit).filter_by(user_id=uid, action="ai.delete_key").count() == 1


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


def test_retired_personal_key_never_reaches_weekly_catalog(client, friend, monkeypatch, caplog):
    from unittest.mock import AsyncMock, Mock

    from sqlalchemy import event

    from app.models import Config
    from app.services import ai, ai_key, maintenance
    from app.tests.ai_history_fixtures import historical_key

    uid = client.get("/api/v1/auth/me", headers=friend).json()["data"]["id"]
    historical_key(client, uid, "fixture-only-legacy-451")
    state = client.app.state
    with state.session_factory() as db:
        assert db.get(UserAIKey, uid).key_cipher == "[retired-personal-credential]"

    decrypt = Mock(side_effect=AssertionError("unexpected personal credential access"))
    fetch = AsyncMock(return_value=[])
    monkeypatch.setattr(ai_key, "decrypt", decrypt)
    monkeypatch.setattr(ai, "fetch_models", fetch)
    personal_queries = []

    def track(conn, cursor, statement, parameters, context, executemany):
        if any(table in statement.lower() for table in ("user_ai_keys", "ai_model_cache")):
            personal_queries.append(1)

    event.listen(state.engine, "before_cursor_execute", track)
    try:
        maintenance.run_maintenance(state.session_factory, state.settings, state.secret)
    finally:
        event.remove(state.engine, "before_cursor_execute", track)

    assert not personal_queries
    decrypt.assert_not_called()
    fetch.assert_not_called()
    with state.session_factory() as db:
        assert db.get(Config, "ai:model-catalog-weekly") is None
        assert db.get(UserAIKey, uid) is not None
    assert "fixture-only-legacy-451" not in caplog.text
