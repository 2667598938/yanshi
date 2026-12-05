"""Owner capability probes through the API and a synthetic upstream."""

import json
import re

import httpx
import pytest
from sqlalchemy import select

from app.config import AIOwnerProbeQuote
from app.models import AIOwnerProbeDaily, AIUsageDaily, Audit
from app.routers import ai_admin
from app.services import ai_model_registry
from app.services.ai_usage import day_key
from app.tests.conftest import login
from app.tests.test_ai import h
from app.tests.test_ai_admin_catalog import _owner
from app.tests.test_ai_admin_connections import FAKE_KEY, PAYLOAD, PREFIX
from app.time import utcnow


MODEL = "synthetic-probe-model"
MAX_COST = 731
CURRENCY = "USD"


@pytest.fixture
def probe(client, monkeypatch):
    headers, with_proof = _owner(client, monkeypatch)
    created = client.post(PREFIX, headers=with_proof(402), json=PAYLOAD)
    assert created.status_code == 201, created.text
    connection_id = created.json()["data"]["connection_id"]
    base = f"{PREFIX}/{connection_id}"
    enabled = client.patch(
        base, headers=with_proof(403), json={"enabled": True, "expected_revision": 1},
    )
    assert enabled.status_code == 200, enabled.text
    connection = enabled.json()["data"]
    with client.app.state.session_factory() as db:
        ai_model_registry.save_refresh(
            db, connection_id, expected_revision=connection["revision"],
            credential_version=connection["credential_version"], started_at=utcnow(),
            models=[{"upstream_model_id": MODEL, "declared_capabilities": {"text": True}}],
        )
        db.commit()

    settings = client.app.state.settings
    settings.ai_owner_probe_daily_budget_micros = MAX_COST * 2
    settings.ai_owner_probe_daily_attempts = 1
    settings.ai_owner_probe_currency = CURRENCY
    settings.ai_owner_probe_quotes = [AIOwnerProbeQuote(
        connection_id=connection_id, model=MODEL, version="", capability="text",
        max_cost_micros=MAX_COST,
    )]
    query = {
        "upstream_model_id": MODEL, "upstream_version": "", "capability": "text",
        "expected_revision": 1,
    }
    return headers, with_proof, f"{base}/models", query


def _probe_body(query):
    return {**query, "expected_max_cost_micros": MAX_COST, "expected_currency": CURRENCY}


def _assert_usage(client, expected):
    with client.app.state.session_factory() as db:
        budget = db.get(AIOwnerProbeDaily, day_key())
        if expected is None:
            assert budget is None
        else:
            assert (budget.attempts, budget.reserved_micros) == expected
        assert db.scalar(select(AIUsageDaily).limit(1)) is None


def _mock_wire(monkeypatch, reply):
    dispatches = []

    def upstream(request):
        dispatches.append(request)
        assert request.method == "POST"
        assert str(request.url) == "https://api.deepseek.com/v1/chat/completions"
        assert request.headers["Authorization"] == f"Bearer {FAKE_KEY}"
        body = json.loads(request.content)
        assert body["model"] == MODEL
        prompt = body["messages"][-1]["content"]
        assert re.fullmatch(r"Reply with exactly this code: [0-9a-f]+", prompt)
        return reply(prompt.split()[-1])

    def mock_platform_client(endpoint, **kwargs):
        assert endpoint == "https://api.deepseek.com/v1"
        return httpx.AsyncClient(transport=httpx.MockTransport(upstream), follow_redirects=False)

    monkeypatch.setattr(ai_admin, "platform_catalog_client", mock_platform_client)
    return dispatches


def test_probe_requires_owner_step_up_and_matching_quote(client, monkeypatch, probe):
    headers, with_proof, url, query = probe
    body = _probe_body(query)

    def unexpected_client(*args, **kwargs):
        pytest.fail("a rejected probe opened an upstream transport")

    monkeypatch.setattr(ai_admin, "platform_catalog_client", unexpected_client)
    member = client.post(
        "/api/v1/admin/members", headers=headers,
        json={"email": "probe-member@test.com", "nickname": "探测成员", "password": "Member2029"},
    )
    assert member.status_code == 200, member.text
    ordinary = h(login(client, "probe-member@test.com", "Member2029")["access_token"])
    assert client.get(f"{url}/probe-quote", params=query).status_code == 401
    assert client.get(f"{url}/probe-quote", params=query, headers=ordinary).status_code == 403
    assert client.post(f"{url}/probe", headers=ordinary, json=body).status_code == 403
    assert client.post(f"{url}/probe", headers=headers, json=body).status_code == 403

    quote = client.get(f"{url}/probe-quote", params=query, headers=headers)
    assert quote.status_code == 200, quote.text
    assert quote.json()["data"]["max_cost_micros"] == MAX_COST
    assert quote.json()["data"]["currency"] == CURRENCY

    for step, override in ((404, {"expected_max_cost_micros": MAX_COST - 1}),
                           (405, {"expected_currency": "CNY"})):
        result = client.post(f"{url}/probe", headers=with_proof(step), json={**body, **override})
        assert result.status_code == 409, result.text

    client.app.state.settings.ai_owner_probe_quotes = []
    quote = client.get(f"{url}/probe-quote", params=query, headers=headers)
    assert quote.status_code == 409, quote.text
    missing = client.post(f"{url}/probe", headers=with_proof(406), json=body)
    assert missing.status_code == 409, missing.text
    _assert_usage(client, None)


def test_text_probe_verifies_and_replay_or_exhaustion_never_dispatches(client, monkeypatch, probe):
    _, with_proof, url, query = probe

    def reply(nonce):
        return httpx.Response(200, json={
            "model": MODEL,
            "choices": [{"message": {"content": nonce}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 21, "completion_tokens": 5},
        })

    dispatches = _mock_wire(monkeypatch, reply)
    proof = with_proof(407)
    body = _probe_body(query)
    result = client.post(f"{url}/probe", headers=proof, json=body)
    assert result.status_code == 200, result.text
    model = result.json()["data"]
    assert model["state"] == "verified"
    assert model["revision"] == query["expected_revision"] + 1
    evidence = model["verified_capabilities"]["text"]
    assert evidence["status"] == "verified"
    assert (evidence["prompt_tokens"], evidence["completion_tokens"]) == (21, 5)
    assert FAKE_KEY not in result.text
    _assert_usage(client, (1, MAX_COST))

    replay = client.post(f"{url}/probe", headers=proof, json=body)
    assert replay.status_code == 403, replay.text
    exhausted = client.post(
        f"{url}/probe", headers=with_proof(408), json={**body, "expected_revision": model["revision"]},
    )
    assert exhausted.status_code == 429, exhausted.text
    assert len(dispatches) == 1
    nonce = json.loads(dispatches[0].content)["messages"][-1]["content"].split()[-1]
    assert nonce not in result.text
    _assert_usage(client, (1, MAX_COST))


def test_upstream_rejection_is_sanitized_and_keeps_owner_reservation(client, monkeypatch, probe):
    _, with_proof, url, query = probe
    upstream_detail = f"uncensored upstream diagnostics including {FAKE_KEY}"

    def reply(_nonce):
        return httpx.Response(403, json={"error": {"message": upstream_detail}})

    dispatches = _mock_wire(monkeypatch, reply)
    result = client.post(f"{url}/probe", headers=with_proof(409), json=_probe_body(query))
    assert result.status_code == 200, result.text
    model = result.json()["data"]
    assert model["state"] == "degraded"
    assert model["verified_capabilities"]["text"]["status"] == "failed"
    assert model["verified_capabilities"]["text"]["reason"] == "upstream_rejected"
    assert len(dispatches) == 1
    assert upstream_detail not in result.text and FAKE_KEY not in result.text
    with client.app.state.session_factory() as db:
        audit_details = db.scalars(select(Audit.detail).where(Audit.action.like("ai.platform.%"))).all()
        assert upstream_detail not in json.dumps(audit_details)
        assert FAKE_KEY not in json.dumps(audit_details)
    _assert_usage(client, (1, MAX_COST))
