"""The explicit live-check CLI must not infer generation authority from a credential."""

import importlib.util
import io
import json
from pathlib import Path

import pytest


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
        verifier, "Provider", lambda *a, **kw: pytest.fail("Must not construct a provider")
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
        verifier, "Provider", lambda *a, **kw: pytest.fail("Must not construct a provider")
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
    from app.services import ai_providers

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
