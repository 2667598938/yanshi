"""Personal independent tests against original main; no production data or upstream sockets.
Known defects FAIL. Missing future contracts SKIP as blocked, never as acceptance passes.
PG-T18 below covers encryption primitives only; full rotation/migration remains blocked.
"""
import asyncio
import socket
from types import SimpleNamespace
from typing import get_args

import httpcore
import httpx
import pytest
from cryptography.exceptions import InvalidTag

from app.config import Settings
from app.errors import ApiError
from app.models import User
from app.schemas.ai import AIKeyInput, AIModelsInput
from app.services import ai, ai_key, outbound
from app.services.security import hash_password
from app.tests.conftest import login

AI = "/api/v1/ai"
HOST = "personal-provider.invalid"
BASE = "https://" + HOST + "/v1"
PUBLIC = "93.184.216.34"
PROD = SimpleNamespace(environment="production", ai_allow_private_hosts=False)


@pytest.fixture
def personal_members(client):
    password = "SyntheticPersonal2026!"
    with client.app.state.session_factory() as db:
        for name in ("personal-a", "personal-b"):
            db.add(User(email=name+"@example.invalid", nickname=name,
                        password_hash=hash_password(password), role="member"))
        db.commit()
    sessions = [login(client, name+"@example.invalid", password)
                for name in ("personal-a", "personal-b")]
    assert sessions[0]["user"]["id"] != sessions[1]["user"]["id"]
    return [{"Authorization": "Bearer "+session["access_token"]} for session in sessions]


@pytest.fixture
def personal_dns(monkeypatch):
    def resolve(host, port, *, type):
        assert host == HOST and port == 443 and type == socket.SOCK_STREAM
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC, port))]
    monkeypatch.setattr(outbound.socket, "getaddrinfo", resolve)


def data(response):
    assert response.status_code == 200, response.text
    return response.json()["data"]


@pytest.mark.parametrize("schema", [AIKeyInput, AIModelsInput])
def test_PG_T01_provider_schema_matches_authoritative_registry(schema):
    registered = set(ai.PROVIDERS)
    declared = set(get_args(schema.model_fields["provider"].annotation))
    assert declared == registered, (
        "missing schema providers="+str(sorted(registered-declared))+
        "; unknown schema providers="+str(sorted(declared-registered)))


@pytest.mark.parametrize("method,path", [("PUT", "key"), ("POST", "models")])
def test_PG_T02_unknown_provider_rejected(client, personal_members, method, path):
    response = client.request(method, AI+"/"+path, headers=personal_members[0],
                              json={"provider": "personal-unregistered", "api_key": "synthetic-key"})
    assert response.status_code == 400
    error = response.json()
    assert error["code"] == 40001 and "body.provider:" in error["detail"]
    assert "synthetic-key" not in response.text


def test_PG_T03_byok_has_explicit_default_off_release_gate():
    # Proposed AI-D13 gap, not a retroactive change to Approved AI-D02.
    field = Settings.model_fields.get("byok_enabled")
    assert getattr(field, "default", None) is False, "explicit default-off BYOK gate is absent"


def test_PG_T05_legacy_model_endpoint_cannot_dispatch_with_default_closed_policy(
        client, personal_members, personal_dns, monkeypatch):
    calls = []
    async def fake_fetch(*args):
        calls.append(True)
        return ["synthetic-model"]
    monkeypatch.setattr(ai, "fetch_models", fake_fetch)
    response = client.post(AI+"/models", headers=personal_members[0],
                           json={"provider": "custom", "base_url": BASE,
                                 "api_key": "synthetic-unused-key"})
    assert not calls, "legacy endpoint dispatched despite absence of the default-closed gate"
    assert response.status_code == 403


def test_PG_T07_encrypted_key_is_bound_to_user_aad():
    cipher = ai_key.encrypt("synthetic-kek", "synthetic-secret", "1001")
    assert ai_key.decrypt("synthetic-kek", cipher, "1001") == "synthetic-secret"
    with pytest.raises(InvalidTag):
        ai_key.decrypt("synthetic-kek", cipher, "1002")


def test_PG_T07_masked_key_api_is_account_private(client, personal_members, personal_dns):
    first, second = personal_members
    first_key, second_key = "abc-synthetic-alpha-1234", "xyz-synthetic-beta-9876"
    payload = {"provider": "custom", "base_url": BASE, "model": "synthetic-model"}
    saved_a = client.put(AI+"/key", headers=first, json={**payload, "api_key": first_key})
    assert data(saved_a)["key_mask"] == "abc...1234"
    empty_b = client.get(AI+"/key", headers=second)
    assert data(empty_b)["configured"] is False
    saved_b = client.put(AI+"/key", headers=second, json={**payload, "api_key": second_key})
    read_a, read_b = client.get(AI+"/key", headers=first), client.get(AI+"/key", headers=second)
    assert data(saved_b)["key_mask"] == "xyz...9876"
    assert data(read_a)["key_mask"] == "abc...1234"
    assert data(read_b)["key_mask"] == "xyz...9876"
    for response in (saved_a, empty_b, saved_b, read_a, read_b):
        assert first_key not in response.text and second_key not in response.text
        assert not {"api_key", "key_cipher"} & data(response).keys()


def test_PG_T10_catalog_cache_isolated_even_for_identical_provider_key(
        client, personal_members, personal_dns, monkeypatch):
    calls = []
    async def fake_fetch(base, key, provider):
        calls.append((base, provider))
        return ["synthetic-model-"+str(len(calls))]
    monkeypatch.setattr(ai, "fetch_models", fake_fetch)
    payload = {"provider": "custom", "base_url": BASE, "api_key": "synthetic-same-key"}
    for headers, model in zip(personal_members, ("synthetic-model-1", "synthetic-model-2")):
        assert data(client.post(AI+"/models", headers=headers, json=payload))["models"] == [model]
    for headers, model in zip(personal_members, ("synthetic-model-1", "synthetic-model-2")):
        cached = data(client.post(AI+"/models", headers=headers, json=payload))
        assert cached["cached"] is True and cached["models"] == [model]
    assert len(calls) == 2


@pytest.mark.parametrize("base", [
    "https://127.0.0.1", "https://[::1]", "https://169.254.169.254",
    "https://[fd00::1]", "https://10.0.0.1", "https://[fe80::1]",
])
def test_PG_T14_nonpublic_ipv4_ipv6_rejected(base):
    with pytest.raises(ApiError) as caught:
        outbound.validate_ai_base(PROD, base)
    assert caught.value.status == 400


def test_PG_T14_mixed_dns_answers_rejected(monkeypatch):
    answers = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC, 443)),
               (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", 443, 0, 0))]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: answers)
    with pytest.raises(ApiError) as caught:
        outbound.validate_ai_base(PROD, BASE)
    assert caught.value.status == 400


def test_PG_T14_resolver_failure_is_closed(monkeypatch):
    def unavailable(*args, **kwargs):
        raise socket.gaierror("synthetic resolver failure")
    monkeypatch.setattr(socket, "getaddrinfo", unavailable)
    with pytest.raises(ApiError) as caught:
        outbound.validate_ai_base(PROD, BASE)
    assert caught.value.status == 400


def test_PG_T14_catalog_redirect_does_not_forward_credentials(monkeypatch):
    seen = []
    def reply(request):
        seen.append(str(request.url))
        return httpx.Response(302, headers={"Location": "https://other.invalid/models"})
    real_client = httpx.AsyncClient
    transport = httpx.MockTransport(reply)
    monkeypatch.setattr(ai.httpx, "AsyncClient", lambda **kw: real_client(transport=transport, **kw))
    catalog = asyncio.run(ai.fetch_models(BASE, "synthetic-key", "custom"))
    assert seen == [BASE+"/models"]
    assert catalog.error["code"] == "AI_UPSTREAM_ERROR"


def test_PG_T15_checked_dns_address_is_bound_to_actual_dial(monkeypatch):
    """Observe real HTTPcore backend argument; abort before any socket/DNS transport I/O.
    This is not a demonstrated production DNS-rebinding exploit or private response.
    An audited egress-proxy solution would require a different boundary-specific test.
    """
    answers = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC, 443))]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: answers)
    targets = []
    async def record_dial(self, host, port, *args, **kwargs):
        targets.append(host.decode("ascii") if isinstance(host, bytes) else host)
        raise httpcore.ConnectError("synthetic stop before socket creation")
    monkeypatch.setattr(httpcore.AnyIOBackend, "connect_tcp", record_dial)
    approved = outbound.validate_ai_base(PROD, BASE)
    asyncio.run(ai.fetch_models(approved, "synthetic-key", "custom"))
    assert targets == [PUBLIC], "hostname was re-delegated after address validation: "+str(targets)


def test_PG_T18_crypto_reencryption_primitive_only():
    old, new, key, owner = "synthetic-old-kek", "synthetic-new-kek", "synthetic-key", "1001"
    original = ai_key.encrypt(old, key, owner)
    with pytest.raises(InvalidTag):
        ai_key.decrypt(new, original, owner)
    changed = ai_key.encrypt(new, ai_key.decrypt(old, original, owner), owner)
    assert ai_key.decrypt(new, changed, owner) == key
    with pytest.raises(InvalidTag):
        ai_key.decrypt(old, changed, owner)


# Actual future contracts are not present at the pinned baseline. Do not invent APIs,
# mock success, or call a skipped case a release pass; Business SHA is required for retest.
@pytest.mark.parametrize("case,dependency", [
    ("PG-T04", "Owner BYOK eligibility publication contract not implemented"),
    ("PG-T06", "multiple personal provider connections and migration not implemented"),
    ("PG-T08", "independent Owner AI credential API/audience unavailable"),
    ("PG-T09", "platform-owned provider credential/read APIs unavailable"),
    ("PG-T11", "versioned model capability verification/publish controller unavailable"),
    ("PG-T12", "explicit user_byok routing and platform fallback contract unavailable"),
    ("PG-T13", "explicit platform routing and personal-key fallback contract unavailable"),
    ("PG-T16", "authoritative Run reservation/settlement and ledger API unavailable"),
    ("PG-T17", "Run create/subscribe replay separation unavailable"),
    ("PG-T18-full", "versioned key rotation workflow and historical conversation proof unavailable"),
    ("PG-T19", "Business multi-connection migration candidate SHA not supplied"),
    ("PG-T20", "Owner AI sensitive configuration/version/audit command unavailable"),
])
def test_future_business_contract_blocked(case, dependency):
    pytest.skip(case+": blocked: "+dependency)
