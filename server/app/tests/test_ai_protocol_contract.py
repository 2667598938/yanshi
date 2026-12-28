"""Offline transport captures. No commercial endpoint or supplier data is contacted."""

import base64
import json
from io import BytesIO

import pytest
from PIL import Image
from test_ai_platform_gateway import HOST, KEY, upstream

from app.services import ai_providers
from app.services.ai_providers import Provider, ProviderError


def provider(protocol="openai_compatible", profile="standard"):
    return Provider(protocol, "https://fixture.invalid/v1", KEY, request_profile=profile)


@pytest.mark.parametrize(
    "profile", ["standard", "completion_tokens", "completion_tokens_no_thinking"]
)
@pytest.mark.parametrize("output,outcome", [(256, "succeeded"), (258, "truncated")])
def test_reasoning_counts_are_inclusive(monkeypatch, profile, output, outcome):
    calls = []

    def fake(base, method, path, headers, payload, **kwargs):
        calls.append((method, path, payload))
        return {
            "model": "xing4.1-preview",
            "usage": {
                "prompt_tokens": 30,
                "completion_tokens": output,
                "total_tokens": 30 + output,
                "completion_tokens_details": {"reasoning_tokens": 256, "text_tokens": output},
            },
            "choices": [{"message": {"content": "38"}, "finish_reason": "stop"}],
        }, "synthetic-ref"

    monkeypatch.setattr(ai_providers, "request_json", fake)
    status, usage, ref, _ = provider(profile=profile).probe("xing4.1-preview", "reasoning")
    assert len(calls) == 1 and calls[0][:2] == ("POST", "/chat/completions")
    body = calls[0][2]
    assert body["model"] == "xing4.1-preview" and body["max_completion_tokens"] == 256
    assert "max_tokens" not in body
    if profile == "completion_tokens_no_thinking":
        assert body["chat_template_kwargs"] == {"enable_thinking": True}
    assert status == outcome and ref == "synthetic-ref"
    assert usage == (30, output, {"reasoning_tokens": 256})


@pytest.mark.parametrize(
    "kind", ["missing", "negative", "above_total", "boolean", "content_filter", "mixed_error"]
)
def test_invalid_reasoning_cannot_verify_a_capability(monkeypatch, kind):
    usage = {
        "prompt_tokens": 30,
        "completion_tokens": 9,
        "completion_tokens_details": {"reasoning_tokens": 8},
    }
    raw = {
        "choices": [
            {"message": {"content": "38", "reasoning_content": "private"}, "finish_reason": "stop"}
        ],
        "usage": usage,
    }
    if kind == "missing":
        del usage["completion_tokens"]
    elif kind == "content_filter":
        raw["choices"][0]["finish_reason"] = "content_filter"
    elif kind == "mixed_error":
        raw["error"] = {"message": KEY}
    else:
        usage["completion_tokens_details"]["reasoning_tokens"] = {
            "negative": -1,
            "above_total": 10,
            "boolean": True,
        }[kind]
    monkeypatch.setattr(ai_providers, "request_json", lambda *a, **kw: (raw, "safe-ref"))
    with pytest.raises(ProviderError) as caught:
        provider().probe("xing4.1-preview", "reasoning")
    assert caught.value.request_id == "safe-ref" and caught.value.http_status == 200
    assert KEY not in repr(vars(caught.value)) and "private" not in repr(vars(caught.value))


def test_visual_protocols_remain_separate(upstream):
    client = Provider("openai_compatible", f"https://{HOST}/v1", KEY)
    status, _, _, _ = client.probe("xing-vl2.0", "vision")
    assert status == "succeeded"
    path, _, payload = upstream[0][0]
    assert path == "/v1/chat/completions" and payload["model"] == "xing-vl2.0"
    image = payload["messages"][0]["content"][1]
    assert image["type"] == "image_url"
    prefix, data = image["image_url"]["url"].split(",")
    assert prefix == "data:image/png;base64"
    with Image.open(BytesIO(base64.b64decode(data, validate=True))) as decoded:
        assert decoded.size == (32, 32) and decoded.getpixel((0, 0)) == (255, 0, 0)
    upstream[2]["http_failure"] = (400, "invalid_request_error")
    anthropic = Provider("anthropic", f"https://{HOST}/anthropic", KEY)
    with pytest.raises(ProviderError, match=r"^upstream_http_error$") as caught:
        anthropic.probe("xing-vl2.0", "vision")
    assert len(upstream[0]) == 2 and upstream[0][-1][0] == "/anthropic/messages"
    assert caught.value.http_status == 400 and KEY not in repr(vars(caught.value))


@pytest.mark.parametrize("method", ["probe", "complete_text"])
def test_error_envelope_must_not_deliver_even_when_mixed_with_content(monkeypatch, method):
    raw = {
        "error": {"message": KEY},
        "choices": [{"message": {"content": "red"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 4, "completion_tokens": 1},
    }
    monkeypatch.setattr(ai_providers, "request_json", lambda *a, **kw: (raw, "safe-ref"))
    with pytest.raises(ProviderError, match=r"^upstream_protocol_error$") as caught:
        if method == "probe":
            provider().probe("xing-vl2.0", "vision")
        else:
            provider().complete_text("m", [{"role": "user", "content": "test"}], 32)
    assert caught.value.reported_usage == (4, 1, {})
    assert KEY not in json.dumps(vars(caught.value))
