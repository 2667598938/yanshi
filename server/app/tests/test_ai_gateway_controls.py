import json

import pytest
from test_ai_platform_gateway import (
    ADMIN,
    AI,
    KEY,
    connection,
    data,
    enable_probes,
    platform,
    upstream,
)

from app.models.ai import AIPlatformConnection
from app.modules.ai.services import ai_providers


def test_metadata_is_only_a_hint_and_retirement_keeps_statement_history(platform, monkeypatch):
    client, admin, member, _ = platform
    cfg = connection(client, admin)
    path = f"{ADMIN}/connections/{cfg['id']}"
    item = {
        "id": "catalog-item",
        "capabilities": {
            "tool_use": {"supported": True},
            "image_input": False,
            "thinking": {"supported": "false"},
            KEY: True,
        },
        "input_modalities": ["text", "image"],
        "output_modalities": ["text"],
    }
    monkeypatch.setattr(ai_providers, "request_json", lambda *a, **kw: ({"data": [item]}, None))
    (model,) = data(client.post(path + "/discover", headers=admin))["items"]
    assert KEY not in json.dumps(model)
    assert model["reported_capabilities"] == ["text", "tools", "vision"]
    assert model["capabilities"] == model["verified_capabilities"] == []
    target = f"{ADMIN}/models/{model['id']}"
    assert client.patch(target, headers=admin, json={"status": "published"}).status_code == 409
    enable_probes(client, admin, model["id"], ["text"])
    item.clear()
    item.update(id="catalog-item", capabilities=["streaming", None, {}])
    (refreshed,) = data(client.post(path + "/discover", headers=admin))["items"]
    assert refreshed["reported_capabilities"] == ["stream_text"]
    assert refreshed["capabilities"] == ["text"]
    monkeypatch.setattr(
        ai_providers,
        "request_json",
        lambda *a, **kw: (
            {
                "choices": [{"message": {"content": "OK"}}],
                "usage": {"prompt_tokens": 8, "completion_tokens": 2},
            },
            "reference",
        ),
    )
    data(client.post(target + "/probe", headers=admin, json={"capability": "text"}))
    data(client.patch(target, headers=admin, json={"status": "published", "access": "all"}))
    data(
        client.put(
            ADMIN + "/routing",
            headers=admin,
            json={"default_model_id": model["id"], "fallback_model_id": None},
        )
    )
    assert data(client.get(AI + "/catalog", headers=member))["default_model_id"] == model["id"]
    assert client.delete(path, headers=member).status_code == 403
    for _ in range(2):
        assert data(client.delete(path, headers=admin))["deleted"]
    with client.app.state.session_factory() as db:
        row = db.get(AIPlatformConnection, cfg["id"])
        assert row.deleted_at and not row.enabled and not row.key_cipher
    assert data(client.get(AI + "/catalog", headers=member))["models"] == []
    assert (
        data(client.get(ADMIN + "/overview", headers=admin))["routing"]["default_model_id"] is None
    )
    for resource in ("connections", "models"):
        assert data(client.get(f"{ADMIN}/{resource}", headers=admin))["items"] == []
    assert client.patch(path, headers=admin, json={"enabled": True}).status_code == 404
    assert client.patch(target, headers=admin, json={"name": "revive"}).status_code == 404
    assert client.post(path + "/discover", headers=admin).status_code == 404
    statement = data(
        client.post(
            path + "/statement-entries",
            headers=admin,
            json={
                "statement_ref": "one",
                "line_ref": "two",
                "provider_request_id": "reference",
                "currency": "USD",
                "amount_minor": 2,
            },
        )
    )
    assert statement["status"] == "matched"
    log = data(client.get(ADMIN + "/audit", headers=admin))["items"]
    assert [r["action"] for r in log].count("connection.delete") == 1
    assert KEY not in json.dumps(log)


@pytest.mark.parametrize("capability", ["text", "stream_text"])
def test_probe_limit_is_bounded_and_never_overrides_cost_budget(platform, upstream, capability):
    client, admin, _, _ = platform
    cfg = connection(client, admin, "anthropic", "/anthropic")
    model = data(
        client.post(
            ADMIN + "/models",
            headers=admin,
            json={"connection_id": cfg["id"], "name": "Testing", "provider_model_id": "probe-item"},
        )
    )
    enable_probes(client, admin, model["id"], [capability])
    path = f"{ADMIN}/models/{model['id']}"
    payload = {"capability": capability, "max_output_tokens": 256}
    for invalid in (
        {"max_output_tokens": 257},
        {"capability": "tools"},
        {"max_output_tokens": True},
    ):
        assert client.post(
            path + "/probe", headers=admin, json={**payload, **invalid}
        ).status_code in (400, 422)
    assert client.post(path + "/probe", headers=admin, json=payload).status_code == 409
    assert not upstream[0]
    data(client.patch(path, headers=admin, json={"probe_max_cost_minor": 70}))
    result = data(client.post(path + "/probe", headers=admin, json=payload))
    assert result["status"] == "succeeded" and result["reserved_cost_minor"] == 70
    assert upstream[0][-1][2]["max_tokens"] == 256
    assert client.post(path + "/probe", headers=admin, json=payload).status_code == 429
    assert len(upstream[0]) == 1


@pytest.mark.parametrize(
    ("protocol", "capability", "status", "reason"),
    [
        ("openai_compatible", "text", 429, "upstream_rate_limited"),
        ("anthropic", "tools", 403, "upstream_access_denied"),
        ("openai_compatible", "stream_text", 503, "upstream_unavailable"),
    ],
)
def test_failed_probe_keeps_only_safe_reference_for_reconciliation(
    platform, upstream, protocol, capability, status, reason
):
    client, admin, member, _ = platform
    cfg = connection(client, admin, protocol, "/anthropic" if protocol == "anthropic" else "/v1")
    path = f"{ADMIN}/connections/{cfg['id']}"
    model = data(client.post(path + "/discover", headers=admin))["items"][0]
    enable_probes(client, admin, model["id"], [capability])
    probe = f"{ADMIN}/models/{model['id']}/probe"
    upstream[0].clear()
    upstream[2].update(http_failure=(status, "fixture"), request_id="safe-reference")
    result = data(client.post(probe, headers=admin, json={"capability": capability}))
    assert result["error"] == reason and result["provider_request_id"] == "safe-reference"
    assert result["status"] == ("failed" if status == 403 else "unknown")
    assert result["requested_model"] == model["provider_model_id"]
    assert result["served_model"] is None and result["model_matches"] is None
    assert result["estimated_cost_minor"] is None and result["cost_minor"] is None
    assert len(upstream[0]) == 1 and KEY not in json.dumps(result)
    entry = {
        "statement_ref": "invoice",
        "line_ref": "row-1",
        "provider_request_id": "safe-reference",
        "currency": "USD",
        "amount_minor": 0,
    }
    first = data(client.post(path + "/statement-entries", headers=admin, json=entry))
    assert first["status"] == "matched_no_estimate" and first["attempt_id"] == result["id"]
    assert data(client.post(path + "/statement-entries", headers=admin, json=entry)) == first
    for resource in ("/logs", "/usage"):
        assert client.get(ADMIN + resource, headers=member).status_code == 403
        row = data(client.get(ADMIN + resource, headers=admin))["items"][0]
        assert row["cost_minor"] == 0 and row["model_matches"] is None
        assert row["provider_request_id"] == result["provider_request_id"]
    for invalid in (KEY, "bad id", "a" * 129):
        upstream[2]["request_id"] = invalid
        result = data(client.post(probe, headers=admin, json={"capability": capability}))
        assert result["provider_request_id"] is None and KEY not in json.dumps(result)
