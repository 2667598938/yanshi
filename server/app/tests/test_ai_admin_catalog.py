"""Owner catalog discovery and last-known-good retention via the real API."""

import base64

import httpx
import pytest

from app.routers import ai_admin
from app.services import ai_owner
from app.services.ai_platform_connections import disable_connection
from app.tests.conftest import login
from app.tests.test_ai import ADMIN, h
from app.tests.test_ai_admin_connections import FAKE_KEY, PAYLOAD, PREFIX, TOTP_SEED


def _owner(client, monkeypatch):
    headers = h(login(client, **ADMIN)["access_token"])
    client.app.state.settings.ai_owner_totp_secret = TOTP_SEED

    def with_proof(step):
        monkeypatch.setattr(ai_owner, "time", lambda: step * 30)
        proof = ai_owner._totp_code(base64.b32decode(TOTP_SEED), step)
        return {**headers, "X-AI-Owner-TOTP": proof}

    return headers, with_proof


def test_owner_catalog_sync_is_bounded_to_connection_and_preserves_results_on_failure(
    client, monkeypatch,
):
    headers, with_proof = _owner(client, monkeypatch)
    created = client.post(PREFIX, headers=with_proof(202), json=PAYLOAD)
    assert created.status_code == 201, created.text
    connection_id = created.json()["data"]["connection_id"]
    url = f"{PREFIX}/{connection_id}/models"
    assert client.get(url).status_code == 401
    assert client.get(url, headers=headers).json()["data"]["models"] == []
    blocked = client.post(f"{url}/sync", headers=with_proof(203))
    assert blocked.status_code == 403
    enabled = client.patch(
        f"{PREFIX}/{connection_id}", headers=with_proof(204),
        json={"enabled": True, "expected_revision": 1},
    )
    assert enabled.status_code == 200, enabled.text

    replies = [
        httpx.Response(200, json={"data": [
            {"id": "synthetic-model", "version": "r1", "supports_vision": True},
        ]}),
        httpx.Response(403),
    ]

    def upstream(request):
        assert str(request.url) == "https://api.deepseek.com/v1/models"
        assert request.headers["Authorization"] == f"Bearer {FAKE_KEY}"
        return replies.pop(0)

    def mock_platform_client(endpoint):
        assert endpoint == "https://api.deepseek.com/v1"
        return httpx.AsyncClient(transport=httpx.MockTransport(upstream), follow_redirects=False)

    monkeypatch.setattr(ai_admin, "platform_catalog_client", mock_platform_client)
    synced = client.post(f"{url}/sync", headers=with_proof(205))
    assert synced.status_code == 200, synced.text
    assert FAKE_KEY not in synced.text
    result = synced.json()["data"]
    first = result["models"][0]
    assert first["upstream_model_id"] == "synthetic-model"
    assert first["upstream_version"] == "r1"
    assert first["state"] == "discovered"
    assert first["verified_capabilities"] == {}
    assert result["last_error_code"] is None

    failed = client.post(f"{url}/sync", headers=with_proof(206))
    assert failed.status_code == 200, failed.text
    result = failed.json()["data"]
    assert result["last_error_code"] == "AI_PERMISSION_DENIED"
    assert result["models"][0]["upstream_model_id"] == "synthetic-model"
    assert result["models"][0]["freshness"] == "stale"


@pytest.mark.parametrize("revoke_before_first_page", [True, False])
def test_catalog_stops_dispatch_after_connection_revocation(client, monkeypatch, revoke_before_first_page):
    headers, with_proof = _owner(client, monkeypatch)
    created = client.post(PREFIX, headers=with_proof(302), json=PAYLOAD)
    connection_id = created.json()["data"]["connection_id"]
    enabled = client.patch(
        f"{PREFIX}/{connection_id}", headers=with_proof(303),
        json={"enabled": True, "expected_revision": 1},
    )
    assert enabled.status_code == 200
    dispatches = []

    def revoke():
        with client.app.state.session_factory() as db:
            disable_connection(db, connection_id, expected_revision=2)
            db.commit()

    def upstream(request):
        dispatches.append(request.url)
        revoke()
        return httpx.Response(200, json={
            "data": [{"id": "synthetic-model"}], "has_more": True, "last_id": "synthetic-model",
        })

    def mock_platform_client(_endpoint):
        if revoke_before_first_page:
            revoke()
        return httpx.AsyncClient(transport=httpx.MockTransport(upstream))

    monkeypatch.setattr(ai_admin, "platform_catalog_client", mock_platform_client)
    url = f"{PREFIX}/{connection_id}/models"
    response = client.post(f"{url}/sync", headers=with_proof(304))
    assert response.status_code == 409, response.text
    assert len(dispatches) == (0 if revoke_before_first_page else 1)
    assert client.get(url, headers=headers).json()["data"]["models"] == []
