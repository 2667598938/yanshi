"""The explicit live-check CLI must not infer generation authority from a credential."""

import importlib.util
import io
import json
from pathlib import Path

import pytest
from test_ai_platform_gateway import HOST, upstream


@pytest.fixture
def verifier():
    path = Path(__file__).resolve().parents[2] / "scripts" / "verify_ai_provider.py"
    spec = importlib.util.spec_from_file_location("provider_verifier", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("allowed", [False, None, "true", 1])
def test_generation_requires_explicit_boolean_and_model_allowlist(verifier, monkeypatch, allowed):
    monkeypatch.setattr(
        verifier,
        "VerificationProvider",
        lambda *a, **kw: pytest.fail("Must not construct a provider"),
    )
    config = {"allow_generation": allowed, "allowed_models": ["model"]}
    assert (
        verifier.run_job(config, {"kind": "probe", "model": "model"})["error"]
        == "generation_not_authorized"
    )
    config.update(allow_generation=True, allowed_models=["different-model"])
    assert (
        verifier.run_job(config, {"kind": "context", "model": "model"})["error"]
        == "generation_not_authorized"
    )


@pytest.mark.parametrize("models", ["prefix-model-suffix", {"model": True}, ["model", None]])
def test_malformed_allowlist_cannot_authorize_substring_or_dictionary_keys(
    verifier, monkeypatch, models
):
    monkeypatch.setattr(
        verifier,
        "VerificationProvider",
        lambda *a, **kw: pytest.fail("Must not construct a provider"),
    )
    result = verifier.run_job(
        {"allow_generation": True, "allowed_models": models}, {"kind": "context", "model": "model"}
    )
    assert result == {"status": "not_run", "error": "generation_not_authorized"}


def test_main_freezes_source_binding_and_filters_json_escaped_credentials(
    verifier, monkeypatch, tmp_path, capsys
):
    secret = 'synthetic-quoted-"-backslash-\\-secret'
    config = {"provider": {"key": secret}}
    inputs = [config, {"provider": "provider"}, {"provider": "provider"}, {"exit": True}]
    monkeypatch.setattr(
        verifier.sys, "stdin", io.StringIO("".join(json.dumps(item) + "\n" for item in inputs))
    )
    destination = tmp_path / "results.json"
    monkeypatch.setattr(verifier.sys, "argv", ["verify", "--output", str(destination)])
    monkeypatch.setattr(verifier, "adapters", lambda: None)
    calls = []

    def revision(*args, **kwargs):
        calls.append(True)
        return "a" * 40 if len(calls) == 1 else "b" * 40

    monkeypatch.setattr(verifier.subprocess, "check_output", revision)
    monkeypatch.setattr(
        verifier, "run_job", lambda *args: {"status": "failed", "nested": [{secret: "value"}]}
    )
    monkeypatch.setattr(verifier.logging, "disable", lambda *args: None)
    verifier.main()
    result = json.loads(destination.read_text())
    assert result["code_revision"] == "a" * 40 and len(calls) == 1
    assert [row["error"] for row in result["records"]] == ["credential_output_blocked"] * 2
    assert secret not in capsys.readouterr().out and secret not in destination.read_text()


def test_verifier_records_safe_mismatch_evidence_without_response_text(verifier, monkeypatch):
    from app.modules.ai.services import ai_providers

    key = "synthetic-test-secret"
    references = []

    def reply(*args, **kwargs):
        references.append("safe-reference")
        kwargs["on_request_id"]("safe-reference")
        return {
            "model": "other-model",
            "usage": {"prompt_tokens": 11, "completion_tokens": 7},
        }, "safe-reference"

    monkeypatch.setattr(ai_providers, "request_json", reply)
    row = verifier.run_job(
        {
            "allow_generation": True,
            "allowed_models": ["model"],
            "base_url": "https://fixture.invalid/v1",
            "key": key,
        },
        {"kind": "context", "model": "model"},
    )
    assert row["status"] == "failed" and row["error"] == "upstream_model_mismatch"
    assert row["http_status"] == 200 and row["served_model"] == "other-model"
    assert row["reported_input_tokens"] == 11 and row["reported_output_tokens"] == 7
    assert row["request_id_sha256"] == verifier.hashlib.sha256(b"safe-reference").hexdigest()
    assert key not in repr(row) and "safe-reference" not in repr(row) and len(references) == 1


def diagnostic_config(model):
    return {
        "allow_generation": True,
        "allowed_models": [model],
        "base_url": "https://fixture.invalid/v1",
        "key": "synthetic-only",
        "proxy_url": "",
    }


@pytest.mark.parametrize(
    ("protocol", "capability", "limit", "required"),
    [
        ("anthropic", "reasoning", 256, 1152),
        ("openai_compatible", "reasoning", 128, 256),
        ("openai_compatible", "tools", 32, 96),
        ("anthropic", "tools", 95, 96),
    ],
)
def test_fixed_probe_exceeding_job_limit_never_reaches_transport(
    verifier, monkeypatch, protocol, capability, limit, required
):
    from app.modules.ai.services import ai_providers

    def no_send(*args, **kwargs):
        pytest.fail("rendered request exceeds authorized output")

    monkeypatch.setattr(ai_providers, "request_json", no_send)
    row = verifier.run_job(
        diagnostic_config("fixture"),
        dict(kind="probe", model="fixture", protocol=protocol, capability=capability, limit=limit),
    )
    assert row["status"] == "not_run" and row["error"] == "probe_limit_exceeded"
    assert row["failure_phase"] == "not_sent"
    assert row["requested_output_limit"] == limit and row["rendered_output_limit"] == required


@pytest.mark.parametrize("count", [256, 258])
def test_teleai_reasoning_counts_are_checked_against_the_sent_limit(verifier, monkeypatch, count):
    from app.modules.ai.services import ai_providers

    model = "xing4.1-preview"
    calls = []

    def reply(base, method, path, headers, body, **kwargs):
        calls.append(path)
        assert body["max_completion_tokens"] == 256 and "max_tokens" not in body
        assert body["chat_template_kwargs"] == {"enable_thinking": True}
        return {
            "model": model,
            "choices": [{"message": {"content": "38"}, "finish_reason": "stop"}],
            "usage": {
                "prompt_tokens": 30,
                "completion_tokens": count,
                "completion_tokens_details": {"reasoning_tokens": count - 2},
            },
        }, None

    monkeypatch.setattr(ai_providers, "request_json", reply)
    row = verifier.run_job(
        diagnostic_config(model),
        dict(
            kind="probe",
            model=model,
            capability="reasoning",
            limit=256,
            profile="completion_tokens_no_thinking",
        ),
    )
    assert calls == ["/chat/completions"]
    assert row["effective_output_limit"] == 256 and row["output_tokens"] == count
    assert row["usage_confirmed"] is (count == 256)
    assert row["status"] == ("passed" if count == 256 else "failed")
    assert row["provider_outcome"] == ("succeeded" if count == 256 else "truncated")


@pytest.mark.parametrize(
    ("model", "protocol", "capability", "profile", "expected"),
    [
        ("xing4.1-preview", "openai_compatible", "text", "completion_tokens_no_thinking", 256),
        (
            "xing4.1-preview",
            "openai_compatible",
            "stream_text",
            "completion_tokens_no_thinking",
            256,
        ),
        ("xing4.1-preview", "anthropic", "stream_text", "standard", 256),
        ("xing4.0-29b-a4b", "anthropic", "text", "standard", 256),
        ("xing-vl2.0", "openai_compatible", "vision", "standard", 32),
        ("deepseek-v4.1-flash", "openai_compatible", "text", "standard", 256),
        ("deepseek-v4.1-flash", "openai_compatible", "stream_text", "standard", 256),
        ("gpt-6.2-sol", "openai_compatible", "tools", "standard", 96),
        ("gemini-4-carbon", "openai_compatible", "vision", "standard", 32),
        ("claude-sonnet-5-6", "anthropic", "text", "standard", 256),
        ("claude-sonnet-5-6", "anthropic", "stream_text", "standard", 256),
    ],
)
def test_local_tls_model_profiles(
    verifier, upstream, model, protocol, capability, profile, expected
):
    config = diagnostic_config(model)
    suffix = "/anthropic" if protocol == "anthropic" else "/v1"
    config["base_url"] = f"https://{HOST}{suffix}"
    seen, _, controls, *_ = upstream
    served = model + ":1214" if model == "deepseek-v4.1-flash" else model
    controls["reply_model"] = served
    if profile == "completion_tokens_no_thinking" and capability == "text":
        controls["wire_replacement"] = ('"content": "38"', '"content": "OK"')
    row = verifier.run_job(
        config,
        dict(kind="probe", model=model, protocol=protocol, capability=capability, profile=profile),
    )
    assert row["status"] == "passed" and row["served_model"] == served
    assert row["effective_output_limit"] == expected and row["usage_confirmed"]
    (call,) = seen
    path, _, body = call
    assert path == suffix + ("/messages" if protocol == "anthropic" else "/chat/completions")
    assert body["model"] == model
    assert bool(body.get("stream")) == (capability == "stream_text")
    if profile == "completion_tokens_no_thinking":
        assert "max_tokens" not in body and body["max_completion_tokens"] == expected
        assert body["chat_template_kwargs"] == {"enable_thinking": False}
    else:
        assert "max_completion_tokens" not in body and body["max_tokens"] == expected


@pytest.mark.parametrize("served", ["deepseek-v4.1-flash:1214", "deepseek-v4-1-flash-1017"])
def test_identical_context_only_the_reported_model_changes(verifier, upstream, served):
    model = "deepseek-v4.1-flash"
    config = diagnostic_config(model)
    config["base_url"] = f"https://{HOST}/v1"
    upstream[2].update(reply_model=served, reply_content="YANSHI_DIAGNOSTIC_28")
    row = verifier.run_job(config, dict(kind="context", model=model))
    (call,) = upstream[0]
    assert call[0] == "/v1/chat/completions" and len(call[2]["messages"]) == 4
    assert call[2]["model"] == model and row["served_model"] == served
    if served.endswith(":1214"):
        assert row["status"] == "passed" and row["effective_output_limit"] == 256
    else:
        assert row["status"] == "failed" and row["error"] == "upstream_model_mismatch"
        assert row["http_status"] == 200 and row["usage_confirmed"] is False
        assert row["effective_output_limit"] == 256


def test_vision_http_400_is_not_replayed_on_another_protocol(verifier, upstream):
    model = "xing-vl2.0"
    config = diagnostic_config(model)
    config["base_url"] = f"https://{HOST}/v1"
    upstream[2].update(http_failure=(400, "fixture"))
    row = verifier.run_job(
        config, dict(kind="probe", protocol="anthropic", model=model, capability="vision")
    )
    (call,) = upstream[0]
    assert call[0] == "/v1/messages" and call[2]["max_tokens"] == 32
    assert "image" in [item["type"] for item in call[2]["messages"][0]["content"]]
    assert row["status"] == "failed" and row["http_status"] == 400
    assert row["error"] == "upstream_http_error"
    assert row["effective_output_limit"] == 32


@pytest.mark.parametrize(
    "limits",
    [{}, {"max_tokens": True}, {"max_tokens": 0}, {"max_tokens": 32, "max_completion_tokens": 32}],
)
def test_unusable_rendered_limits_cannot_send(verifier, monkeypatch, limits):
    from app.modules.ai.services import ai_providers

    monkeypatch.setattr(ai_providers.Provider, "_render", lambda *a, **kw: limits)
    monkeypatch.setattr(ai_providers, "request_json", lambda *a, **kw: pytest.fail("no transport"))
    row = verifier.run_job(
        diagnostic_config("fixture"), dict(kind="context", model="fixture", limit=32)
    )
    assert row["status"] == "not_run" and row["error"] == "invalid_rendered_limit"
    assert row["failure_phase"] == "not_sent"


@pytest.mark.parametrize(
    "answer,signal,passed", [("38", 36, True), ("37", 36, False), ("38", 0, False)]
)
def test_bounded_reasoning_checks_answer_and_signal(verifier, monkeypatch, answer, signal, passed):
    from app.modules.ai.services import ai_providers

    model = "xing4.1-preview"
    calls = []

    def reply(base, method, path, headers, body, **kwargs):
        calls.append(body)
        return {
            "model": model,
            "choices": [{"message": {"content": answer}, "finish_reason": "stop"}],
            "usage": {
                "prompt_tokens": 18,
                "completion_tokens": 41,
                "completion_tokens_details": {"reasoning_tokens": signal},
            },
        }, None

    monkeypatch.setattr(ai_providers, "request_json", reply)
    row = verifier.run_job(
        diagnostic_config(model),
        dict(
            kind="probe",
            model=model,
            capability="reasoning",
            profile="completion_tokens_no_thinking",
        ),
    )
    (body,) = calls
    assert body["max_completion_tokens"] == 256 and body["chat_template_kwargs"] == {
        "enable_thinking": True
    }
    assert (row["status"] == "passed") is passed
    assert "8*7/2+5*4/2" in body["messages"][0]["content"]
