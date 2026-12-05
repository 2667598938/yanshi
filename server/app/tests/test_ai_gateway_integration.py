"""Exercise ordinary AI gateway admission through the existing HTTP routes."""

import asyncio
import json

import pytest
from fastapi.middleware.asyncexitstack import AsyncExitStackMiddleware
from sqlalchemy import select
from starlette.requests import ClientDisconnect

from app.models import AIConversation, AIMessage, AIOwnerProbeDaily, AIUsageDaily, User
from app.routers import ai as ai_router
from app.services import ai, ai_agent, ai_model_governance, ai_model_registry
from app.services import ai_platform_connections, ai_probe_budget, ai_usage
from app.tests.conftest import login
from app.tests.test_ai import ADMIN, friend, h
from app.time import utcnow


PREFIX = "/api/v1/ai"
MODEL = "synthetic-platform-model"
VERSION = "r1"
REAL_STREAM_OPENAI = ai.stream_openai


@pytest.fixture
def published_model(client, friend):
    state = client.app.state
    with state.session_factory.begin() as db:
        member = db.scalar(select(User).where(User.email == "ai1@test.com"))
        connection = ai_platform_connections.create_connection(
            db, state.settings, state.secret,
            provider_id="deepseek", endpoint="", display_name="合成模型连接",
            api_key="synthetic-platform-only-credential",
        )
        connection_id = connection["connection_id"]
        enabled = ai_platform_connections.update_connection(db, connection_id, expected_revision=1, enabled=True)
        ai_model_registry.save_refresh(
            db, connection_id, expected_revision=enabled["revision"],
            credential_version=enabled["credential_version"], started_at=utcnow(),
            models=[{"upstream_model_id": MODEL, "upstream_version": VERSION}],
        )
        identity = (connection_id, MODEL, VERSION)
        revision = 1
        for capability in ("text", "streaming", "vision"):
            snapshot = ai_model_governance.prepare_probe(db, *identity, expected_revision=revision)
            result = ai_model_governance.record_probe(
                db, snapshot, capability=capability, result={"status": "verified"},
            )
            revision = result["revision"]
        result = ai_model_governance.replace_access(
            db, *identity, expected_revision=revision, user_ids=[member.id], roles=[], memberships=[],
        )
        result = ai_model_governance.transition_model(
            db, *identity, action="publish", expected_revision=result["revision"],
        )
        assert result["state"] == "published"
    return {"connection_id": connection_id, "upstream_model_id": MODEL, "upstream_version": VERSION}


@pytest.fixture
def second_member(client):
    admin = h(login(client, **ADMIN)["access_token"])
    created = client.post(
        "/api/v1/admin/members", headers=admin,
        json={"email": "gateway-other@test.com", "nickname": "网关成员", "password": "Member2029"},
    )
    assert created.status_code == 200, created.text
    headers = h(login(client, "gateway-other@test.com", "Member2029")["access_token"])
    key = client.put(
        f"{PREFIX}/key", headers=headers,
        json={"provider": "deepseek", "model": "other-model", "api_key": "synthetic-legacy-member-key"},
    )
    assert key.status_code == 200, key.text
    return headers


@pytest.fixture
def blocked_execution(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("platform admission reached private data, credentials, a budget, or an upstream adapter")

    for module, name in (
        (ai_router, "user_content"), (ai_router, "account_context"),
        (ai_platform_connections, "connection_for_execution"),
        (ai_usage, "reserve"), (ai_probe_budget, "reserve"),
        (ai, "call_model"), (ai, "stream_model"), (ai_agent, "run_agent"),
    ):
        monkeypatch.setattr(module, name, unexpected)


def _assert_no_execution_state(client, conversation_id=None):
    with client.app.state.session_factory() as db:
        assert db.scalar(select(AIMessage).limit(1)) is None
        assert db.scalar(select(AIUsageDaily).limit(1)) is None
        assert db.scalar(select(AIOwnerProbeDaily).limit(1)) is None
        if conversation_id is not None:
            conversation = db.get(AIConversation, conversation_id)
            assert conversation.busy_until is None and conversation.request_token is None


@pytest.mark.parametrize("path", ["chat", "chat/stream", "mistake-extract"])
def test_eligible_platform_request_stops_before_context_and_accounting(
    client, friend, published_model, blocked_execution, path,
):
    if path == "chat":
        deleted = client.delete(f"{PREFIX}/key", headers=friend)
        assert deleted.status_code == 200, deleted.text
    created = client.post(f"{PREFIX}/conversations", headers=friend, json={"scene": "review"})
    assert created.status_code == 200, created.text
    conversation_id = created.json()["data"]["id"]
    if path == "mistake-extract":
        request_data = {"image_key": "synthetic-missing-attachment"}
    else:
        request_data = {"content": "本人复盘", "conversation_id": conversation_id, "scene": "review"}
    response = client.post(
        f"{PREFIX}/{path}", headers=friend,
        json={**request_data, "source": "platform", "platform_model": published_model},
    )
    assert response.status_code == 409, response.text
    assert response.json()["code"] == 40920
    if path == "chat/stream":
        assert not response.headers["content-type"].startswith("text/event-stream")
    _assert_no_execution_state(client, conversation_id)


def test_platform_denial_is_opaque_even_when_a_personal_key_exists(
    client, friend, second_member, published_model, blocked_execution,
):
    body = {"content": "private account context", "source": "platform", "platform_model": published_model}
    unauthorized = client.post(f"{PREFIX}/chat", headers=second_member, json=body)
    unknown = client.post(
        f"{PREFIX}/chat", headers=second_member,
        json={**body, "platform_model": {**published_model, "upstream_version": "unknown"}},
    )
    unsupported = client.post(f"{PREFIX}/chat", headers=friend, json={**body, "use_tools": True})
    assert unauthorized.status_code == unknown.status_code == unsupported.status_code == 403
    assert unauthorized.json() == unknown.json() == unsupported.json()
    assert MODEL not in unauthorized.text and published_model["connection_id"] not in unauthorized.text
    _assert_no_execution_state(client)


def test_platform_admission_is_independent_of_exhausted_legacy_quota(
    client, friend, published_model, blocked_execution,
):
    settings = client.app.state.settings
    settings.ai_free_daily_limit = 1
    day = ai_usage.day_key()
    with client.app.state.session_factory.begin() as db:
        member = db.scalar(select(User).where(User.email == "ai1@test.com"))
        member.vip_until = None
        member.vip_permanent = False
        member_id = member.id
        db.add(AIUsageDaily(user_id=member_id, day=day, requests=1, succeeded=1))

    body = {"content": "private account context"}
    legacy = client.post(f"{PREFIX}/chat", headers=friend, json=body)
    assert legacy.status_code == 429, legacy.text
    platform = {**body, "source": "platform", "platform_model": published_model}
    pending = client.post(f"{PREFIX}/chat", headers=friend, json=platform)
    assert pending.status_code == 409, pending.text
    assert pending.json()["code"] == 40920
    unknown = client.post(
        f"{PREFIX}/chat", headers=friend,
        json={**platform, "platform_model": {**published_model, "upstream_version": "unknown"}},
    )
    assert unknown.status_code == 403, unknown.text
    assert unknown.json()["code"] == 40301
    assert MODEL not in unknown.text and published_model["connection_id"] not in unknown.text
    with client.app.state.session_factory() as db:
        usage = db.get(AIUsageDaily, (member_id, day))
        assert (usage.requests, usage.succeeded, usage.failed) == (1, 1, 0)
        assert db.scalar(select(AIOwnerProbeDaily).limit(1)) is None


@pytest.mark.parametrize("disconnect_at", ["headers", "first_delta"])
@pytest.mark.parametrize("through_middleware", [False, True], ids=["route", "full-app"])
def test_stream_send_disconnect_releases_owned_conversation_and_accounts_once(
    client, friend, monkeypatch, disconnect_at, through_middleware,
):
    partial = "未生成完整回答"
    adapter_events = []

    async def mock_upstream(*args):
        adapter_events.append("opened")
        try:
            if disconnect_at == "headers":
                # Middleware may start pulling the body before the outer header send fails.
                await asyncio.Event().wait()
            yield {"delta": partial}
            if not through_middleware:
                pytest.fail("the provider stream resumed after the client disconnected")
            await asyncio.Event().wait()
        finally:
            adapter_events.append("closed")

    monkeypatch.setattr(ai, "stream_openai", REAL_STREAM_OPENAI)
    monkeypatch.setattr(ai, "stream_openai_compat", mock_upstream)
    created = client.post(f"{PREFIX}/conversations", headers=friend, json={})
    assert created.status_code == 200, created.text
    conversation_id = created.json()["data"]["id"]
    path = f"{PREFIX}/chat/stream"
    data = json.dumps({"content": "形成一个学习计划", "conversation_id": conversation_id}).encode("utf-8")
    scope = {
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"}, "http_version": "1.1",
        "method": "POST", "scheme": "http", "path": path, "raw_path": path.encode("ascii"),
        "root_path": "", "query_string": b"", "client": ("testclient", 50000),
        "server": ("testserver", 80), "app": client.app,
        "headers": [(b"content-type", b"application/json"), (b"authorization", friend["Authorization"].encode("ascii"))],
    }

    async def run_request():
        received = False
        disconnected = asyncio.Event()

        async def receive():
            nonlocal received
            if received:
                await disconnected.wait()
                return {"type": "http.disconnect"}
            received = True
            return {"type": "http.request", "body": data, "more_body": False}

        async def send(message):
            assert not disconnected.is_set()
            if message["type"] == "http.response.start":
                assert message["status"] == 200
                if disconnect_at != "headers":
                    return
            else:
                assert disconnect_at == "first_delta"
                assert message["type"] == "http.response.body"
                assert json.loads(message["body"].removeprefix(b"data: ")) == {"type": "delta", "text": partial}
            disconnected.set()
            raise OSError("synthetic client disconnect")

        # Test the route response by itself and through the real application's middleware.
        app = client.app if through_middleware else AsyncExitStackMiddleware(client.app.router)
        try:
            await asyncio.wait_for(app(scope, receive, send), timeout=5)
        except (ClientDisconnect, OSError):
            pass
        assert disconnected.is_set()
        # Check before asyncio.run finalizes any generators the response neglected to close.
        if disconnect_at == "headers" and not through_middleware:
            assert adapter_events == []
        elif disconnect_at == "headers":
            assert adapter_events in ([], ["opened", "closed"])
        else:
            assert adapter_events == ["opened", "closed"]
        with client.app.state.session_factory() as db:
            conversation = db.get(AIConversation, conversation_id)
            assert conversation.busy_until is None and conversation.request_token is None
            usage = db.get(AIUsageDaily, (conversation.user_id, ai_usage.day_key()))
            assert (usage.requests, usage.failed, usage.succeeded) == (1, 1, 0)
            messages = db.scalars(select(AIMessage).where(AIMessage.conversation_id == conversation_id)
                                  .order_by(AIMessage.id)).all()
            if disconnect_at == "headers":
                assert [message.role for message in messages] == ["user"]
            else:
                assert [message.role for message in messages] == ["user", "assistant"]
                assert messages[1].content == partial
                trace = json.loads(messages[1].tool_trace)
                assert trace["interrupted"] and trace["aborted"]

    asyncio.run(run_request())


def test_explicit_legacy_source_dispatches_only_for_an_owned_conversation(client, friend, second_member, monkeypatch):
    dispatched = []

    async def mock_openai(base, key, model, messages, max_tokens):
        dispatched.append((model, messages[-1]["content"]))
        return {"content": "legacy response", "prompt_tokens": 11, "completion_tokens": 2}

    monkeypatch.setattr(ai, "call_openai", mock_openai)
    created = client.post(f"{PREFIX}/conversations", headers=friend, json={})
    assert created.status_code == 200, created.text
    conversation_id = created.json()["data"]["id"]
    body = {"source": "user_byok", "content": "same legacy route", "conversation_id": conversation_id}
    unauthorized = client.post(f"{PREFIX}/chat", headers=second_member, json=body)
    assert unauthorized.status_code == 404, unauthorized.text
    assert dispatched == []

    sent = client.post(f"{PREFIX}/chat", headers=friend, json=body)
    assert sent.status_code == 200, sent.text
    assert sent.json()["data"]["reply"] == "legacy response"
    assert dispatched == [("test-model", "same legacy route")]
    opened = client.get(f"{PREFIX}/conversations/{conversation_id}", headers=friend)
    assert opened.status_code == 200, opened.text
    assert [(item["role"], item["content"]) for item in opened.json()["data"]["messages"]] == [
        ("user", "same legacy route"), ("assistant", "legacy response"),
    ]
