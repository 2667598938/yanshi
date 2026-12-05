"""Egress and credential compatibility at the model gateway boundary."""

import asyncio
import socket

import httpcore
import httpx
import pytest

from app.config import Settings
from app.models import AIUsageDaily, UserAIKey
from app.services import ai_key
from app.services.outbound import model_egress, model_http_client
from app.tests.conftest import login
from app.tests.test_ai import ADMIN, h


def test_parallel_model_origins_keep_separate_pinned_connections(monkeypatch):
    domains = {"api.deepseek.com": "8.8.8.8", "api.openai.com": "1.1.1.1"}
    sockets = []

    def resolve(host, port, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (domains[host], port))]

    async def connect(_, host, port, *args):
        sockets.append((host, port))
        return httpcore.AsyncMockStream([b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}"])

    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    monkeypatch.setattr(httpcore.AnyIOBackend, "connect_tcp", connect)
    settings = Settings(_env_file=None, environment="production")

    async def read(host, other):
        with model_egress(settings, f"https://{host}/v1"):
            async with model_http_client(1) as client:
                await asyncio.sleep(0)
                response = await client.get(f"https://{host}/v1/models")
                assert response.status_code == 200
                with pytest.raises(httpx.ConnectError):
                    await client.get(f"https://{other}/v1/models")

    async def run():
        await asyncio.gather(
            read("api.deepseek.com", "api.openai.com"),
            read("api.openai.com", "api.deepseek.com"),
        )

    asyncio.run(run())
    assert sorted(sockets) == [("1.1.1.1", 443), ("8.8.8.8", 443)]


def test_production_gateway_requires_public_dns_even_with_development_override(monkeypatch):
    def resolve(*args, **kwargs):
        return [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("fd00::1", 443, 0, 0))]

    async def unexpected(*args, **kwargs):
        pytest.fail("non-public peer reached the connection backend")

    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    monkeypatch.setattr(httpcore.AnyIOBackend, "connect_tcp", unexpected)
    settings = Settings(_env_file=None, environment="production", ai_allow_private_hosts=True)

    async def run():
        with model_egress(settings, "https://api.deepseek.com/v1"):
            async with model_http_client(1) as client:
                with pytest.raises(httpx.ConnectError):
                    await client.get("https://api.deepseek.com/v1/models")

    asyncio.run(run())


def test_production_new_byok_uses_independent_master_with_legacy_decode(client, monkeypatch):
    headers = h(login(client, **ADMIN)["access_token"])
    state = client.app.state
    settings = state.settings
    settings.ai_key_enc_secret = ""
    monkeypatch.setattr("app.routers.ai.validate_ai_base", lambda _settings, base: base)
    monkeypatch.setattr("app.services.ai_gateway.validate_ai_base", lambda _settings, base: base)
    key = "synthetic-byok-provider-test-only"
    request = {"provider": "deepseek", "api_key": key}
    historical = client.put("/api/v1/ai/key", headers=headers, json=request)
    assert historical.status_code == 200, historical.text
    settings.environment = "production"
    assert client.get("/api/v1/ai/key", headers=headers).json()["data"]["configured"] is True
    assert client.post("/api/v1/ai/chat", headers=headers, json={"content": "测试"}).status_code == 503
    assert client.post("/api/v1/ai/models", headers=headers, json={"provider": "deepseek"}).status_code == 503
    with state.session_factory() as db:
        assert db.query(AIUsageDaily).count() == 0

    denied = client.put("/api/v1/ai/key", headers=headers, json=request)
    assert denied.status_code == 503, denied.text
    assert key not in denied.text

    settings.ai_key_enc_secret = "synthetic-ai-encryption-key-for-testing-only"

    async def adapter(base_url, api_key, model, messages, max_tokens):
        assert api_key == key
        return {"content": "已读取历史密钥"}

    monkeypatch.setattr("app.services.ai.call_openai", adapter)
    compatible = client.post("/api/v1/ai/chat", headers=headers, json={"content": "测试"})
    assert compatible.status_code == 200, compatible.text
    assert compatible.json()["data"]["reply"] == "已读取历史密钥"
    saved = client.put("/api/v1/ai/key", headers=headers, json=request)
    assert saved.status_code == 200, saved.text
    assert key not in saved.text

    with state.session_factory() as db:
        row = db.query(UserAIKey).one()
        assert ai_key.decrypt(settings.ai_key_enc_secret, row.key_cipher, str(row.user_id)) == key
        old = ai_key.encrypt(state.secret, key, str(row.user_id))
        assert ai_key.decrypt_legacy_user_key(settings, state.secret, old, user_id=row.user_id) == key
