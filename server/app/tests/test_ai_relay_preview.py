import json
from types import SimpleNamespace

import httpx
import pytest

from app.config import Settings
from app.services import ai_relay_preview
from app.services.ai_providers import ProviderError

KEY = "fixture-key-secret"


def settings(**extra):
    values = {
        "environment": "test",
        "ai_isolated_free_enabled": True,
        "ai_relay_preview_user_id": 9,
        "ai_relay_preview_base_url": "https://relay.example.test/v1",
        "ai_relay_preview_api_key": KEY,
    }
    return Settings(**(values | extra))


def test_preview_refuses_production_nonfree_wrong_account_and_custom_paths():
    for config, user in (
        (settings(environment="production"), 9),
        (settings(ai_isolated_free_enabled=False), 9),
        (settings(), 10),
        (settings(ai_relay_preview_base_url="https://relay.example.test/v1?token=abc"), 9),
        (settings(ai_relay_preview_base_url="http://relay.example.test/v1"), 9),
    ):
        with pytest.raises(ProviderError, match="upstream_unavailable"):
            ai_relay_preview.make_preview(config, user)


def transport(monkeypatch, chunks, status=200):
    deltas = []
    requests = []

    class Stream(httpx.SyncByteStream):
        def __iter__(self):
            yield from chunks(deltas)

    def request(req):
        requests.append(req)
        return httpx.Response(
            status,
            headers={
                "Content-Type": "text/event-stream",
                "X-Oneapi-Request-Id": "fixture-ref",
            },
            stream=Stream(),
        )

    client = httpx.Client
    monkeypatch.setattr(
        ai_relay_preview.httpx,
        "Client",
        lambda **kw: client(transport=httpx.MockTransport(request), **kw),
    )
    return SimpleNamespace(
        deltas=deltas, requests=requests, relay=ai_relay_preview.make_preview(settings(), 9)
    )


def frame(content=None, stop=None, usage=None):
    choices = []
    if content is not None or stop is not None:
        choices = [
            {"index": 0, "delta": {"content": content} if content else {}, "finish_reason": stop}
        ]
    item = {"model": "model-a", "choices": choices}
    if usage is not None:
        item["usage"] = usage
    return ("data: " + json.dumps(item, ensure_ascii=False) + "\n\n").encode()


def test_preview_emits_before_eof_and_does_not_claim_wire_usage(monkeypatch):
    def chunks(deltas):
        # Split a multibyte character and its envelope over arbitrary TCP reads.
        chunk = frame("研")
        boundary = chunk.index("研".encode()) + 1
        yield chunk[:boundary]
        yield chunk[boundary:]
        assert deltas == ["研"]
        yield frame("时")
        yield frame(stop="stop")
        yield frame(usage={"prompt_tokens": 12, "completion_tokens": 2, "total_tokens": 14})
        yield b"data: [DONE]\n\n"

    f = transport(monkeypatch, chunks)
    refs = []
    result = f.relay.stream_text(
        "model-a",
        [],
        500,
        on_delta=f.deltas.append,
        on_request_id=refs.append,
    )
    assert result == ("研时", None, None, False, "model-a")
    assert f.deltas == ["研", "时"] and refs == ["fixture-ref"]
    request = f.requests[0]
    assert str(request.url) == "https://relay.example.test/v1/chat/completions"
    assert json.loads(request.content)["stream_options"] == {"include_usage": True}


def test_preview_captures_error_reference_and_does_not_relay_error_body(monkeypatch):
    f = transport(monkeypatch, lambda _: iter([b"fixture sensitive content"]), status=403)
    refs = []
    with pytest.raises(ProviderError, match=r"^upstream_unavailable$"):
        f.relay.stream_text("model-a", [], 500, on_delta=f.deltas.append, on_request_id=refs.append)
    assert f.deltas == [] and refs == ["fixture-ref"]


def test_preview_blocks_split_secret(monkeypatch):
    def chunks(_):
        yield frame("safe fixture-")
        yield frame("key-secret")
        yield frame(stop="stop")
        yield b"data: [DONE]\n\n"

    f = transport(monkeypatch, chunks)
    with pytest.raises(ProviderError, match=r"^upstream_protocol_error$"):
        f.relay.stream_text(
            "model-a", [], 500, on_delta=f.deltas.append, on_request_id=lambda _: None
        )
    assert f.deltas == ["safe "]
