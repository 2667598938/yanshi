import asyncio

import httpx
import pytest

from app.modules.ai.services.ai import fetch_models
from app.tests.test_ai import friend


@pytest.mark.parametrize(
    "status,code",
    [
        (401, "AI_KEY_INVALID"),
        (402, "AI_NO_QUOTA"),
        (404, "AI_NO_MODELS_API"),
        (429, "AI_RATE_LIMITED"),
        (500, "AI_UPSTREAM_ERROR"),
    ],
)
def test_model_catalog_classifies_without_exposing_provider_secrets(monkeypatch, status, code):
    class FakeClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get(self, *args, **kwargs):
            return httpx.Response(
                status, json={"error": "secret-provider-key"}, headers={"Retry-After": "99"}
            )

    monkeypatch.setattr("app.modules.ai.services.ai.httpx.AsyncClient", FakeClient)
    result = asyncio.run(fetch_models("https://api.deepseek.com/v1", "private-key"))
    assert not result and result.error["code"] == code
    assert "secret-provider-key" not in str(result.error) and "private-key" not in str(result.error)
    if status == 429:
        assert result.error["retry_after"] == 99


def _mock_catalog_response(monkeypatch, payload):
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kwargs: real_client(transport=transport, **kwargs)
    )


def test_fetch_models_returns_all_models_past_old_200_cap(monkeypatch):
    rows = [{"id": f"vendor/model-{i}"} for i in range(350)]
    _mock_catalog_response(monkeypatch, {"data": rows})
    result = asyncio.run(fetch_models("https://www.678api.com/v1", "mock-key"))
    assert len(result) == 350
    assert result[0] == "vendor/model-0" and result[-1] == "vendor/model-349"
    assert len(result.details) == 350


def test_fetch_models_accepts_models_key_and_deduplicates(monkeypatch):
    _mock_catalog_response(
        monkeypatch,
        {"models": [{"id": "a"}, {"id": "b"}, {"id": "a"}, {"id": ""}, {"nope": "c"}]},
    )
    result = asyncio.run(fetch_models("https://www.678api.com/v1", "mock-key"))
    assert result == ["a", "b"]


def test_retired_personal_discovery_cannot_send_a_supplied_key_upstream(
    client, friend, monkeypatch
):
    async def unexpected(*args):
        pytest.fail("retired personal discovery contacted the provider")

    monkeypatch.setattr("app.modules.ai.services.ai.fetch_models", unexpected)
    for refresh in (False, True):
        response = client.post(
            "/api/v1/ai/models",
            headers=friend,
            json={
                "provider": "deepseek",
                "api_key": "private-fixture-key",
                "force_refresh": refresh,
            },
        )
        assert (response.status_code, response.json()["code"]) == (409, 40920)
        assert "private-fixture-key" not in response.text
