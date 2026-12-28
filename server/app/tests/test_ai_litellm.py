"""Boundary tests for the installed adapters, without any upstream account."""

import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

import pytest

from app.modules.ai.services import ai_litellm
from app.modules.ai.services.ai_providers import Provider, ProviderError


def client(protocol):
    return Provider(protocol, "https://gateway.invalid/v1", str(uuid4()))


def test_cold_sdk_and_all_probe_conversions_do_not_open_a_network_connection():
    # A fresh interpreter catches lazy imports, including downloads attempted and
    # swallowed by the SDK. Audit hooks are local to this short-lived process.
    script = """
import sys
from uuid import uuid4
from app.modules.ai.services.ai_providers import Provider

attempts = []
def offline(event, args):
    if event in {"socket.getaddrinfo", "socket.connect", "socket.sendto", "subprocess.Popen"}:
        attempts.append(event)
        raise RuntimeError("offline")

sys.addaudithook(offline)
for protocol in ("openai_compatible", "anthropic"):
    provider = Provider(protocol, "https://gateway.invalid", str(uuid4()))
    for capability in ("text", "vision", "tools", "reasoning"):
        provider._probe_payload("synthetic/model", capability)
    provider._completion_payload(
        "synthetic/model", [{"role": "user", "content": "https://media.invalid/file.pdf"}], 17,
        stream=True,
    )
assert not attempts, attempts
"""
    subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[2],
        env={
            **os.environ,
            "LITELLM_OFFLINE_MODE": "false",
            "LITELLM_LOCAL_MODEL_COST_MAP": "false",
        },
        check=True,
        timeout=90,
    )


@pytest.mark.parametrize("protocol", ["anthropic", "openai_compatible"])
def test_request_reaches_real_sdk_without_credentials_or_client_settings(protocol, monkeypatch):
    provider = client(protocol)
    config = ai_litellm.adapters()[0 if provider.anthropic else 1]
    original = config.transform_request
    calls = []

    def inspected(self, **kwargs):
        assert kwargs["headers"] == kwargs["litellm_params"] == {}
        assert provider.key not in repr(kwargs) and provider.base_url not in repr(kwargs)
        calls.append(kwargs["model"])
        return original(self, **kwargs)

    monkeypatch.setattr(config, "transform_request", inspected)
    turns = [
        {"role": "system", "content": "研时"},
        {"role": "user", "content": "上一轮"},
        {"role": "assistant", "content": "历史回复"},
        {"role": "user", "content": "任意长文本" * 1300},
    ]
    snapshot = deepcopy(turns)
    model = str(uuid4())
    payload = provider._completion_payload(model, turns, 311, stream=True)
    tools = provider._probe_payload(model, "tools")
    image = provider._probe_payload(model, "vision")["messages"][0]["content"][1]
    assert turns == snapshot and calls == [model] * 3
    assert payload["model"] == model and payload["max_tokens"] == 311 and payload["stream"]
    if provider.anthropic:
        assert payload["system"] == [{"type": "text", "text": "研时"}]
        assert [t["content"][0]["text"] for t in payload["messages"]] == [
            t["content"] for t in turns[1:]
        ]
        assert tools["tool_choice"] == {"type": "tool", "name": "record_probe"}
        assert tools["tools"][0]["input_schema"]["required"] == ["result"]
        assert image["source"]["media_type"] == "image/png" and image["source"]["type"] == "base64"
    else:
        assert payload["messages"] == turns and payload["stream_options"]["include_usage"]
        assert tools["tool_choice"]["function"]["name"] == "record_probe"
        assert image["image_url"]["url"].startswith("data:image/png;base64,")


@pytest.mark.parametrize("modification", ["media", "role", "extra", "model", "limit", "error"])
def test_forbidden_media_and_adapter_drift_fail_closed(modification, monkeypatch, caplog):
    provider = client("anthropic")
    message = {"role": "user", "content": "sensitive synthetic input"}
    calls = []

    def altered(self, **kwargs):
        calls.append(True)
        if modification == "error":
            raise ValueError(message["content"])
        return {
            "model": "other" if modification == "model" else kwargs["model"],
            "max_tokens": 1025 if modification == "limit" else 1024,
        }

    monkeypatch.setattr(ai_litellm.adapters()[0], "transform_request", altered)
    if modification == "media":
        message["content"] = [{"type": "image_url", "image_url": {"url": "https://media.invalid"}}]
    elif modification == "role":
        message["role"] = "tool"
    elif modification == "extra":
        message["tools"] = []
    with pytest.raises(ProviderError, match=r"^upstream_protocol_error$"):
        provider._completion_payload("synthetic", [message], 1024)
    assert bool(calls) == (modification in {"model", "limit", "error"})
    assert "sensitive synthetic input" not in caplog.text
