"""Failure evidence must stay useful without accepting overspend or model replacement."""

import json

import pytest
from test_ai_isolated_wallet import balance, events, send, wallet, wallet_database
from test_ai_platform_gateway import (
    ADMIN,
    HOST,
    KEY,
    connection,
    data,
    enable_probes,
    platform,
    upstream,
)
from test_ai_wallet_statements import configure, report, statement

from app.modules.ai.services import ai_providers
from app.modules.ai.services.ai_providers import BeforeSendError, Provider, ProviderError


def response(protocol, capability, outputs, *, model="requested"):
    text = "red" if capability == "vision" else "38" if capability == "reasoning" else "OK"
    if protocol == "anthropic":
        blocks = [{"type": "text", "text": text}]
        if capability == "tools":
            blocks = [
                {
                    "type": "tool_use",
                    "id": "call-1",
                    "name": "record_probe",
                    "input": {"result": "verified"},
                }
            ]
        elif capability == "reasoning":
            blocks.insert(0, {"type": "thinking", "thinking": "synthetic"})
        return {
            "model": model,
            "content": blocks,
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 7, "output_tokens": outputs},
        }
    message = {"content": text}
    if capability == "tools":
        message["tool_calls"] = [
            {"function": {"name": "record_probe", "arguments": '{"result":"verified"}'}}
        ]
    elif capability == "reasoning":
        message["reasoning_content"] = "synthetic"
    return {
        "model": model,
        "choices": [{"finish_reason": "stop", "message": message}],
        "usage": {
            "prompt_tokens": 7,
            "completion_tokens": outputs,
            "completion_tokens_details": {"reasoning_tokens": 1},
        },
    }


@pytest.mark.parametrize("protocol", ["openai_compatible", "anthropic"])
@pytest.mark.parametrize(
    "capability,limit", [("text", 32), ("vision", 32), ("tools", 96), ("reasoning", 256)]
)
def test_every_probe_checks_the_actual_payload_limit_even_with_normal_stop(
    monkeypatch, protocol, capability, limit
):
    actual_limit = 1152 if protocol == "anthropic" and capability == "reasoning" else limit
    calls = []

    def reply(*args, **kwargs):
        calls.append(args[4])
        kwargs["on_request_id"]("safe-ref")
        return response(protocol, capability, actual_limit + 1), "safe-ref"

    monkeypatch.setattr(ai_providers, "request_json", reply)
    provider = Provider(protocol, "https://fixture.invalid/v1", KEY)
    status, usage, ref, _ = provider.probe("requested", capability)
    assert status == "truncated" and usage[1] == actual_limit + 1
    assert ref == "safe-ref" and len(calls) == 1
    assert calls[0].get("max_completion_tokens", calls[0].get("max_tokens")) == actual_limit


@pytest.mark.parametrize("method", ["probe", "complete_text"])
@pytest.mark.parametrize("reference", ["safe-ref", KEY, "invalid id", "a" * 129])
def test_model_mismatch_keeps_safe_failure_evidence_and_never_returns_text(
    monkeypatch, method, reference
):
    def reply(*args, **kwargs):
        if kwargs.get("on_request_id"):
            kwargs["on_request_id"](reference)
        return response("openai_compatible", "text", 3, model="different-model"), reference

    monkeypatch.setattr(ai_providers, "request_json", reply)
    provider = Provider("openai_compatible", "https://fixture.invalid/v1", KEY)
    provider.require_model_match = True
    observed = []
    with pytest.raises(ProviderError, match=r"^upstream_model_mismatch$") as caught:
        if method == "probe":
            provider.probe("requested", "text")
        else:
            provider.complete_text(
                "requested", [{"role": "user", "content": "OK"}], 32, on_request_id=observed.append
            )
    error = caught.value
    assert error.served_model == "different-model"
    assert error.request_id == ("safe-ref" if reference == "safe-ref" else None)
    assert error.reported_usage == (7, 3, {"reasoning_tokens": 1})
    assert observed == (
        ["safe-ref"] if method == "complete_text" and reference == "safe-ref" else []
    )
    assert KEY not in repr(vars(error))


def test_before_send_subtype_and_missing_usage_are_preserved(monkeypatch):
    failure = BeforeSendError("dns_failed")
    monkeypatch.setattr(
        ai_providers, "request_json", lambda *a, **kw: (_ for _ in ()).throw(failure)
    )
    provider = Provider("openai_compatible", "https://fixture.invalid/v1", KEY)
    with pytest.raises(BeforeSendError) as caught:
        provider.complete_text("requested", [{"role": "user", "content": "OK"}], 32)
    assert caught.value is failure
    assert failure.request_id is None and not hasattr(failure, "reported_usage")


@pytest.mark.parametrize("method", ["complete_text", "stream_text"])
def test_http_failure_retains_only_status_fixed_terms_and_safe_reference(upstream, method):
    upstream[2].update(http_failure=(400, "unsupported_image"), request_id="safe-http-ref")
    provider = Provider("openai_compatible", f"https://{HOST}/v1", KEY)
    with pytest.raises(ProviderError, match=r"^upstream_http_error$") as caught:
        getattr(provider, method)("requested", [{"role": "user", "content": "OK"}], 32)
    error = caught.value
    assert error.http_status == 400 and error.request_id == "safe-http-ref"
    assert set(error.diagnostic_terms) == {"image", "unsupported"}
    assert not hasattr(error, "reported_usage") and not isinstance(error, BeforeSendError)
    assert KEY not in repr(vars(error)) and len(upstream[0]) == 1


def test_invalid_failure_usage_is_not_fabricated(monkeypatch):
    raw = response("openai_compatible", "text", 3, model="different-model")
    raw["usage"] = {
        "prompt_tokens": True,
        "completion_tokens": -1,
        "completion_tokens_details": {"reasoning_tokens": "secret"},
    }
    monkeypatch.setattr(ai_providers, "request_json", lambda *a, **kw: (raw, "safe-ref"))
    provider = Provider("openai_compatible", "https://fixture.invalid/v1", KEY)
    provider.require_model_match = True
    with pytest.raises(ProviderError) as caught:
        provider.complete_text("requested", [{"role": "user", "content": "OK"}], 32)
    assert caught.value.reported_usage == (None, None, {})
    assert caught.value.request_id == "safe-ref"


def test_admin_reasoning_overshoot_is_not_verified_and_keeps_reported_usage(platform, upstream):
    client, admin, _, _ = platform
    channel = connection(client, admin)
    model = data(client.post(f"{ADMIN}/connections/{channel['id']}/discover", headers=admin))[
        "items"
    ][0]
    enable_probes(client, admin, model["id"], ["reasoning"])
    upstream[2].update(
        completion_tokens=258, finish_reason="stop", request_id="reasoning-overshoot"
    )
    attempt = data(
        client.post(
            f"{ADMIN}/models/{model['id']}/probe", headers=admin, json={"capability": "reasoning"}
        )
    )
    assert attempt["status"] == "truncated" and attempt["output_tokens"] == 258
    assert attempt["provider_request_id"] == "reasoning-overshoot"
    model = next(
        m
        for m in data(client.get(ADMIN + "/models", headers=admin))["items"]
        if m["id"] == model["id"]
    )
    assert "reasoning" not in model["verified_capabilities"]
    assert len(upstream[0]) == 2  # one directory GET plus one generation POST


def test_wallet_model_mismatch_diagnostics_never_authorize_a_debit(wallet, upstream):
    channel = configure(wallet)
    upstream[2].update(reply_model="different-model", request_id="mismatch-bill")
    receipt = events(send(wallet, "mismatch"))[-1]["receipt"]
    assert receipt["reason"] == "provider_model_mismatch" and receipt["debited_units"] == 0
    assert balance(wallet)["available"] == 2000
    view = report(wallet, receipt["run_id"])
    assert (
        view["provider_request_id"] == "mismatch-bill"
        and view["provider_usage_quality"] == "unknown"
    )
    assert view["input_tokens"] is None and view["output_tokens"] is None
    assert data(statement(wallet, channel, "mismatch-bill"))["wallet_run_id"] == receipt["run_id"]
    assert len(upstream[0]) == 1
