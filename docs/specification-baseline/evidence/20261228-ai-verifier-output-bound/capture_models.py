"""Reconstruct request settings only, with no live transport or original prompts."""

import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from app.services.ai_providers import BeforeSendError, PinnedHTTPSConnection
from scripts.verify_ai_provider import run_job

ROOT = Path(__file__).resolve().parent.parent
HISTORY = ROOT / "20261228-ai-sdk-live-validation/results.json"
FAILURES = ROOT / "20261228-ai-provider-failure-evidence/live-results.json"


def capture(record):
    model = record["model"]
    protocol = record["protocol"]
    profile = (
        "completion_tokens_no_thinking"
        if model == "xing4.1-preview" and protocol == "openai_compatible"
        else "standard"
    )
    config = {
        "allowed_models": [model],
        "allow_generation": True,
        "base_url": "https://provider.example.com/v1",
        "key": "local-only-placeholder",
        "proxy_url": "",
        "profile": profile,
    }
    kind = record["kind"]
    job = dict(kind=kind, model=model, protocol=protocol, limit=256)
    if kind == "probe":
        job["capability"] = record["capability"]
    captured = []

    def observe(method, path, body):
        assert method == "POST" and body["model"] == model
        setting = {
            k: body[k]
            for k in ("max_tokens", "max_completion_tokens", "stream", "chat_template_kwargs")
            if k in body
        }
        captured.append(dict(path=path, settings=setting))
        raise BeforeSendError("offline_capture")

    def regular(base_url, method, suffix, headers, payload, **kwargs):
        assert base_url == config["base_url"]
        observe(method, "/v1" + suffix, payload)

    def stream(method, path, *, headers, body):
        observe(method, path, json.loads(body))

    with (
        patch("app.services.ai_providers.request_json", side_effect=regular),
        patch.object(PinnedHTTPSConnection, "request", side_effect=stream),
        patch("socket.getaddrinfo", side_effect=AssertionError("unexpected DNS")),
        patch("socket.socket.connect", side_effect=AssertionError("unexpected connection")),
    ):
        result = run_job(config, job)
    assert result["failure_phase"] == "not_sent" and result["error"] == "offline_capture"
    (wire,) = captured
    expected = "/v1/messages" if protocol == "anthropic" else "/v1/chat/completions"
    assert wire["path"] == expected
    assert result["effective_output_limit"] <= job["limit"]
    return {
        "provider": record["provider"],
        "protocol": protocol,
        "requested": model,
        "test": record.get("capability") or kind,
        "historical_status": record["status"],
        "historical_served_model": record.get("served_model"),
        "offline_profile": profile,
        **wire,
    }


def main():
    historical = json.loads(HISTORY.read_bytes())["records"]
    failures = json.loads(FAILURES.read_bytes())["records"]
    rows = [capture(r) for r in historical if r["kind"] != "catalog" and r["status"] == "passed"]
    rows.extend(capture(r) for r in failures)
    assert all(r["provider"] in ("tianyi", "678") for r in rows)
    payload = {
        "live": False,
        "history_sha256": hashlib.sha256(HISTORY.read_bytes()).hexdigest(),
        "failures_sha256": hashlib.sha256(FAILURES.read_bytes()).hexdigest(),
        "rows": rows,
    }
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
