"""Protocol and persistence checks using synthetic data."""
import asyncio
from datetime import timedelta

import httpx
import pytest

from app.models import AIConversation, AIMessage
from app.routers.ai import checkpoint, msg_dict, run_trace
from app.services import ai
from app.services.ai_stream import OutputTruncated, StreamInterrupted, decode_event, sse_data
from app.time import utcnow
from conftest import login


def read_wire(wire):
    async def chunks():
        for value in wire:
            yield bytes([value])

    async def collect():
        return [decode_event(payload) async for payload in sse_data(chunks())]

    return asyncio.run(collect())


def test_utf8_crlf_multiline_duplicate_tail_order():
    event = 'id: 9\r\ndata: {"type":"delta",\r\ndata: "text":"你好"}\r\n\r\n'
    wire = ': heartbeat\r\n\r\n' + event + event + 'id: 10\r\ndata: {"type":"done"}'
    assert read_wire(wire.encode()) == [{"type": "delta", "text": "你好"}, {"type": "done"}]


@pytest.mark.parametrize("wire", [
    b'data: {"type":\n\ndata: {"type":"done"}\n\n',
    b'data: {"text":"\xf0\x9f',
    b'id: 2\ndata: {}\n\nid: 1\ndata: {}',
])
def test_bad_stream_cannot_complete(wire):
    with pytest.raises(StreamInterrupted):
        read_wire(wire)



def test_truncated_exception_does_not_expose_partial_text_in_its_message():
    error = OutputTruncated("private generated text")
    assert error.content == "private generated text"
    assert "private generated text" not in str(error)
    assert "private generated text" not in repr(error)


def test_truncated_provider_response_retains_exact_usage(monkeypatch):
    # The diagnostic against TeleAI showed that usage arrives after the length frame.
    wire = (
        'data: {"choices":[{"delta":{"content":"alpha"}}]}\r\n\r\n'
        'data: {"choices":[{"delta":{"content":""},"finish_reason":"length"}]}\r\n\r\n'
        'data: {"choices":[],"usage":{"prompt_tokens":18,"completion_tokens":1}}\r\n\r\n'
        'data: [DONE]\r\n\r\n'
    )
    original_client = httpx.AsyncClient
    transport = httpx.MockTransport(lambda request: httpx.Response(
        200, text=wire, headers={"X-Eop-Request-Id": "test-truncated-request"}
    ))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original_client(transport=transport, **kwargs))

    async def replay():
        partial = []
        with pytest.raises(OutputTruncated) as caught:
            async for chunk in ai.stream_openai_compat("https://example.com/v1/chat/completions", "fixture-key", {}):
                partial.append(chunk["delta"])
        assert partial == ["alpha"]
        observed = caught.value.observation
        assert (observed["prompt_tokens"], observed["completion_tokens"], observed["provider_request_id"]) == (
            18, 1, "test-truncated-request",
        )

    asyncio.run(replay())


def owner_headers(client):
    login_data = login(client, "admin@test.com", "Admin2028")
    return {"Authorization": "Bearer " + login_data["access_token"]}


@pytest.mark.parametrize("path", ["/chat", "/chat/stream", "/runs"])
def test_platform_gate_for_auto_and_manual(client, path):
    headers = owner_headers(client)
    for selector in ({}, {"model_mode": "auto"}, {"model_mode": "manual", "model_id": "selected"}):
        response = client.post("/api/v1/ai" + path, headers=headers, json={"content": "synthetic", **selector})
        assert (response.status_code, response.json()["code"]) == (409, 40920)
    assert client.put("/api/v1/ai/key", headers=headers, json={}).status_code == 403
    response = client.post("/api/v1/ai/models", headers=headers, json={})
    assert (response.status_code, response.json()["code"]) == (409, 40920)


def test_admin_ordinary_entry_is_blocked_without_supplier_egress(client, monkeypatch):
    calls = []

    def forbidden(*args, **kwargs):
        calls.append(1)
        raise AssertionError("供应商出站被调用")

    monkeypatch.setattr(httpx, "AsyncClient", forbidden)
    headers = owner_headers(client)
    for path in ("/chat", "/chat/stream", "/runs"):
        response = client.post("/api/v1/ai" + path, headers=headers,
                               json={"content": "synthetic", "model_mode": "manual",
                                     "model_id": "selected"})
        assert (response.status_code, response.json()["code"]) == (409, 40920)
    assert calls == []


def test_catalog_exposes_block_and_learning_opt_out(client):
    response = client.get("/api/v1/ai/catalog", headers=owner_headers(client))
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["models"] == []
    assert (data["chat_available"], data["blocked_code"]) == (False, 40920)
    assert data["personal_api_enabled"] is False
    assert data["learning_records_opt_out"] is True


def test_router_declares_learning_records_opt_out_capability():
    from app.routers.ai import LEARNING_RECORDS_OPT_OUT
    assert LEARNING_RECORDS_OPT_OUT is True


@pytest.mark.parametrize("state", ["succeeded", "truncated", "canceled", "failed", "interrupted"])
def test_run_checkpoint_terminal_is_persistent_and_immutable(client, state):
    db_factory = client.app.state.session_factory
    run_id = "a" * 32
    with db_factory() as db:
        convo = AIConversation(user_id=1)
        db.add(convo)
        db.flush()
        msg = AIMessage(conversation_id=convo.id, role="assistant", content="",
                        tool_trace=run_trace(run_id, "waiting_first_token"))
        db.add(msg)
        db.commit()
        mid, cid = msg.id, convo.id
        assert msg_dict(msg)["state"] == "waiting_first_token"
        assert checkpoint(db, mid, run_id, "streaming", "partial") == "streaming"
        reason = "synthetic terminal reason" if state != "succeeded" else None
        observation = {"prompt_tokens": 18, "completion_tokens": 1} if state == "truncated" else None
        assert checkpoint(db, mid, run_id, state, "answer", reason=reason, result=observation) == state
        assert checkpoint(db, mid, run_id, "failed", "late writer") == state
    detail = client.get(f"/api/v1/ai/conversations/{cid}", headers=owner_headers(client)).json()["data"]
    saved = detail["messages"][0]
    assert (saved["state"], saved["reason"], saved["content"], saved["run_id"]) == (state, reason, "answer", run_id)
    if state == "truncated":
        assert (saved["prompt_tokens"], saved["completion_tokens"]) == (18, 1)


@pytest.mark.parametrize("expired", [True, False])
def test_history_recovers_expired_lease_and_explicit_cancel_preserves_partial(client, expired):
    run_id = "b" * 32
    with client.app.state.session_factory() as db:
        expiry = utcnow() + timedelta(minutes=-1 if expired else 1)
        convo = AIConversation(user_id=1, request_token=run_id, busy_until=expiry)
        db.add(convo)
        db.flush()
        msg = AIMessage(conversation_id=convo.id, role="assistant", content="partial",
                        tool_trace=run_trace(run_id, "streaming"))
        db.add(msg)
        db.commit()
        mid, cid = msg.id, convo.id
    headers = owner_headers(client)
    path = f"/api/v1/ai/conversations/{cid}"
    state = client.get(path, headers=headers).json()["data"]["messages"][0]["state"]
    assert state == ("interrupted" if expired else "streaming")
    response = client.post(f"/api/v1/ai/messages/{mid}/cancel", headers=headers, json={"run_id": run_id})
    assert response.status_code == 200
    state = "interrupted" if expired else "canceled"
    assert response.json()["data"]["state"] == state
    saved = client.get(path, headers=headers).json()["data"]["messages"][0]
    assert (saved["state"], saved["content"]) == (state, "partial")
    assert saved["reason"]
