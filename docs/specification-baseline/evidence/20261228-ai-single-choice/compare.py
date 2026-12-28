"""Compare synthetic responses at the rendered request boundary. Never send."""

import base64
import hashlib
import json
from unittest.mock import patch

from app.services.ai_providers import ProviderError
from scripts.verify_ai_provider import run_job


def compare(model, capability, response, protocol="openai_compatible"):
    config = {
        "allowed_models": [model],
        "allow_generation": True,
        "base_url": "https://fixture.invalid/v1",
        "key": "offline-placeholder",
        "proxy_url": "",
        "profile": "completion_tokens_no_thinking" if model == "xing4.1-preview" else "standard",
    }
    job = {
        "model": model,
        "protocol": protocol,
        "kind": "context" if capability is None else "probe",
        "capability": capability,
    }
    with (
        patch("socket.getaddrinfo", side_effect=AssertionError("DNS")),
        patch("socket.socket.connect", side_effect=AssertionError("connect")),
        patch("app.services.ai_providers.request_json") as transport,
    ):
        if isinstance(response, ProviderError):
            transport.side_effect = response
        else:
            transport.return_value = response, None
        result = run_job(config, job)
    transport.assert_called_once()
    base, method, suffix, _, body = transport.call_args.args
    assert base == config["base_url"] and method == "POST" and body["model"] == model
    assert suffix == ("/messages" if protocol == "anthropic" else "/chat/completions")
    print(
        model,
        "/v1" + suffix,
        result.get("served_model"),
        result.get("output_tokens"),
        result.get("effective_output_limit"),
        result["status"],
        result.get("error") or result.get("provider_outcome"),
    )
    return body, result


def answer(model, content, count):
    return {
        "model": model,
        "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": count},
    }


def main():
    requests = []
    for served, expected in (
        ("deepseek-v4.1-flash:1214", "passed"),
        ("deepseek-v4-1-flash-1017", "failed"),
    ):
        body, row = compare("deepseek-v4.1-flash", None, answer(served, "YANSHI_DIAGNOSTIC_28", 7))
        assert len(body["messages"]) == 4 and row["status"] == expected
        if expected == "failed":
            assert row["error"] == "upstream_model_mismatch" and not row["usage_confirmed"]
        requests.append(body)
    assert requests[0] == requests[1]
    print(
        "equal context payloads",
        hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest(),
    )

    model = "xing4.1-preview"
    for count, breakdown, signal, outcome in [
        (256, 256, False, "succeeded"),
        (258, 256, False, "truncated"),
        (256, None, False, "failed"),
        (256, None, True, "succeeded"),
    ]:
        response = answer(model, "38", count)
        if breakdown is not None:
            response["usage"]["completion_tokens_details"] = {"reasoning_tokens": breakdown}
        if signal:
            response["choices"][0]["message"]["reasoning_content"] = "fixture"
        body, row = compare(model, "reasoning", response)
        assert body["chat_template_kwargs"]["enable_thinking"] is True
        assert body["max_completion_tokens"] == 256 and row["output_tokens"] == count
        assert row["provider_outcome"] == outcome
    body, row = compare(model, "text", answer(model, "OK", 2))
    assert body["chat_template_kwargs"]["enable_thinking"] is False and row["status"] == "passed"

    model = "xing-vl2.0"
    body, row = compare(model, "vision", answer(model, "red", 2))
    assert row["status"] == "passed"
    blocks = body["messages"][0]["content"]
    uri = next(b["image_url"]["url"] for b in blocks if b["type"] == "image_url")
    error = ProviderError("upstream_http_error")
    error.http_status = 400
    body, row = compare(model, "vision", error, "anthropic")
    assert row["http_status"] == 400 and row["status"] == "failed"
    blocks = body["messages"][0]["content"]
    source = next(b["source"] for b in blocks if b["type"] == "image")
    assert source["type"] == "base64" and source["media_type"] == "image/png"
    assert uri == "data:image/png;base64," + source["data"]
    print("equal PNG", hashlib.sha256(base64.b64decode(source["data"], validate=True)).hexdigest())


if __name__ == "__main__":
    main()
