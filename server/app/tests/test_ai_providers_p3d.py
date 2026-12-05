"""P3-d：模型扩展（Claude/Gemini/Qwen/豆包）与 Key 简化。全部 mock，不打真实网络。"""

import asyncio
import json
import socket

import httpx
import pytest

from app.config import Settings
from app.errors import ApiError
from app.schemas.ai import AIKeyInput, AIModelsInput
from app.services import ai
from app.tests.conftest import login
from app.tests.test_ai import ADMIN, friend, h  # noqa: F401


def mock_async(monkeypatch, handler):
    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: client(**dict(kwargs, transport=httpx.MockTransport(handler))),
    )


def anthropic_ok(text="你好，同学", stop="end_turn", in_tok=10, out_tok=5):
    return httpx.Response(
        200,
        json={
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "content": [{"type": "text", "text": text}],
            "model": "claude-sonnet-4-5",
            "stop_reason": stop,
            "usage": {"input_tokens": in_tok, "output_tokens": out_tok},
        },
    )


def openai_ok(text="你好，同学"):
    return httpx.Response(
        200,
        json={
            "choices": [
                {"message": {"content": text}, "finish_reason": "stop"}
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        },
    )


# ---------------------------------------------------------------- 服务商表

def test_provider_endpoints_and_capability_defaults():
    assert ai.PROVIDERS["claude"]["base_url"] == "https://api.anthropic.com"
    assert ai.PROVIDERS["gemini"]["base_url"] == (
        "https://generativelanguage.googleapis.com/v1beta/openai"
    )
    assert ai.PROVIDERS["qwen"]["base_url"] == (
        "https://dashscope.aliyuncs.com/compatible-mode/v1"
    )
    assert ai.PROVIDERS["doubao"]["base_url"] == "https://ark.cn-beijing.volces.com/api/v3"
    # 2026-12-01 扩展：新增 7 家的 base_url 以官方文档为准。
    assert ai.PROVIDERS["qianfan"]["base_url"] == "https://qianfan.baidubce.com/v2"
    assert ai.PROVIDERS["qianfan"]["default_model"] == "ernie-5.1"
    assert ai.PROVIDERS["spark"]["base_url"] == (
        "https://maas-api.cn-huabei-1.xf-yun.com/v2"
    )
    assert ai.PROVIDERS["spark"]["default_model"] == "spark-x2.6"
    assert ai.PROVIDERS["baichuan"]["base_url"] == "https://api.baichuan-ai.com/v1"
    assert ai.PROVIDERS["baichuan"]["default_model"] == "Baichuan4-Turbo"
    assert ai.PROVIDERS["minimax"]["base_url"] == "https://api.minimaxi.com/v1"
    assert ai.PROVIDERS["minimax"]["default_model"] == "MiniMax-M3.1-Flash"
    assert ai.PROVIDERS["stepfun"]["base_url"] == "https://api.stepfun.com/v1"
    assert ai.PROVIDERS["stepfun"]["default_model"] == "step-5-preview"
    assert ai.PROVIDERS["hunyuan"]["base_url"] == (
        "https://api.hunyuan.cloud.tencent.com/v1"
    )
    assert ai.PROVIDERS["hunyuan"]["default_model"] == "hunyuan-turbos-latest"
    assert ai.PROVIDERS["yi"]["base_url"] == "https://api.lingyiwanwu.com/v1"
    assert ai.PROVIDERS["yi"]["default_model"] == "yi-lightning"
    caps = ai.provider_capabilities("claude")
    assert caps["supports_tools"] is False  # Anthropic 原生工具格式与本站不兼容，仅对话
    assert caps["supports_images"] is True
    assert ai.provider_capabilities("deepseek")["supports_tools"] is True
    assert ai.provider_capabilities("gemini")["supports_tools"] is True
    assert ai.provider_capabilities("qwen")["supports_tools"] is True
    assert ai.provider_capabilities("doubao")["supports_tools"] is True


def test_provider_catalog_matches_request_validation(client):
    headers = h(login(client, **ADMIN)["access_token"])
    assert client.get("/api/v1/ai/providers").status_code == 401
    response = client.get("/api/v1/ai/providers", headers=headers)
    assert response.status_code == 200
    catalog = response.json()["data"]
    ids = [entry["id"] for entry in catalog["providers"]]
    assert ids == list(ai.PROVIDERS)
    assert catalog["default_provider"] == AIKeyInput().provider == AIModelsInput().provider
    for entry in catalog["providers"]:
        assert set(entry) == {
            "id", "label", "base_url", "default_model",
            "supports_images", "supports_tools", "note",
        }
    for schema in (AIKeyInput, AIModelsInput):
        assert schema.model_json_schema()["properties"]["provider"]["enum"] == ids
        for provider in ids:
            assert schema(provider=provider).provider == provider


def test_registered_provider_works_for_key_and_model_catalog(client, monkeypatch):
    headers = h(login(client, **ADMIN)["access_token"])
    monkeypatch.setattr("app.routers.ai.validate_ai_base", lambda settings, base: base)

    def handle(request):
        assert str(request.url) == "https://maas-api.cn-huabei-1.xf-yun.com/v2/models"
        assert request.headers["Authorization"] == "Bearer synthetic-provider-test-key"
        return httpx.Response(200, json={"data": [{"id": "test-model"}]})

    mock_async(monkeypatch, handle)
    payload = {"provider": "spark", "api_key": "synthetic-provider-test-key"}
    response = client.put("/api/v1/ai/key", headers=headers, json=payload)
    assert response.status_code == 200, response.text
    assert "synthetic-provider-test-key" not in response.text

    response = client.post("/api/v1/ai/models", headers=headers, json={"provider": "spark"})
    assert response.status_code == 200, response.text
    assert response.json()["data"]["models"] == ["test-model"]

    for method, path in ((client.put, "key"), (client.post, "models")):
        response = method(f"/api/v1/ai/{path}", headers=headers, json={"provider": "unknown"})
        assert response.status_code == 400, response.text


# ---------------------------------------------------------------- Claude：模型列表

def test_fetch_models_claude_uses_anthropic_endpoint(monkeypatch):
    seen = {}

    def handle(request):
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("x-api-key")
        seen["version"] = request.headers.get("anthropic-version")
        assert request.url.path == "/v1/models"
        return httpx.Response(200, json={"data": [
            {"id": "claude-sonnet-4-5"},
            {"id": "claude-haiku-4-5"},
        ]})

    mock_async(monkeypatch, handle)
    result = asyncio.run(
        ai.fetch_models("https://api.anthropic.com", "sk-ant-mock-key", "claude")
    )
    assert result == ["claude-sonnet-4-5", "claude-haiku-4-5"]
    assert seen["key"] == "sk-ant-mock-key"
    assert seen["version"] == "2023-06-01"
    assert all(d["supports_images"] is True for d in result.details)


def test_fetch_models_claude_key_error_is_explicit(monkeypatch):
    mock_async(monkeypatch, lambda r: httpx.Response(401, json={"error": {"message": "bad key"}}))
    result = asyncio.run(
        ai.fetch_models("https://api.anthropic.com", "bad-key", "claude")
    )
    assert not result
    assert result.error["code"] == "AI_KEY_INVALID"


def test_fetch_models_claude_follows_pagination(monkeypatch):
    seen = []

    def handle(request):
        after = request.url.params.get("after_id")
        seen.append(after)
        if after is None:
            return httpx.Response(200, json={
                "data": [{"id": "claude-a"}],
                "has_more": True,
                "last_id": "page-2",
            })
        return httpx.Response(200, json={
            "data": [{"id": "claude-b"}],
            "has_more": False,
            "last_id": "page-2",
        })

    mock_async(monkeypatch, handle)
    result = asyncio.run(
        ai.fetch_models("https://api.anthropic.com", "sk-ant-mock-key", "claude")
    )
    assert result == ["claude-a", "claude-b"]
    assert seen == [None, "page-2"]


# ---------------------------------------------------------------- Claude：对话

def test_call_anthropic_converts_openai_messages(monkeypatch):
    seen = {}

    def handle(request):
        seen["headers"] = dict(request.headers)
        payload = json.loads(request.content)
        seen["payload"] = payload
        assert request.url.path == "/v1/messages"
        return anthropic_ok()

    mock_async(monkeypatch, handle)
    result = asyncio.run(
        ai.call_anthropic(
            "https://api.anthropic.com", "sk-ant-mock-key", "claude-sonnet-4-5",
            [
                {"role": "system", "content": "系统人设"},
                {"role": "user", "content": "讲一下极限"},
            ],
        )
    )
    assert result["content"] == "你好，同学"
    assert result["prompt_tokens"] == 10 and result["completion_tokens"] == 5
    assert seen["headers"]["x-api-key"] == "sk-ant-mock-key"
    assert seen["headers"]["anthropic-version"] == "2023-06-01"
    assert seen["payload"]["system"] == "系统人设"
    assert seen["payload"]["model"] == "claude-sonnet-4-5"
    assert seen["payload"]["messages"] == [{"role": "user", "content": "讲一下极限"}]


def test_call_anthropic_key_error_is_explicit(monkeypatch):
    mock_async(
        monkeypatch,
        lambda r: httpx.Response(401, json={"error": {"type": "authentication_error"}}),
    )
    with pytest.raises(ApiError, match="Key 无效"):
        asyncio.run(
            ai.call_anthropic(
                "https://api.anthropic.com", "bad-key", "claude-sonnet-4-5",
                [{"role": "user", "content": "hi"}],
            )
        )


def test_stream_anthropic_yields_deltas_then_usage(monkeypatch):
    sse = (
        'event: message_start\ndata: {"type": "message_start", "message": {"usage": {"input_tokens": 3, "output_tokens": 0}}}\n\n'
        'event: content_block_delta\ndata: {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "你好"}}\n\n'
        'event: content_block_delta\ndata: {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "，同学"}}\n\n'
        'event: message_delta\ndata: {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 5}}\n\n'
        'event: message_stop\ndata: {"type": "message_stop"}\n\n'
    )

    def handle(request):
        assert request.url.path == "/v1/messages"
        return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})

    mock_async(monkeypatch, handle)

    async def read():
        return [
            chunk
            async for chunk in ai.stream_anthropic(
                "https://api.anthropic.com", "sk-ant-mock-key", "claude-sonnet-4-5",
                [{"role": "user", "content": "hi"}],
            )
        ]

    chunks = asyncio.run(read())
    assert "".join(c.get("delta", "") for c in chunks) == "你好，同学"
    assert chunks[-1]["usage"]["prompt_tokens"] == 3
    assert chunks[-1]["usage"]["completion_tokens"] == 5


def test_call_model_dispatches_by_provider(monkeypatch):
    def handle(request):
        if request.url.host == "api.anthropic.com":
            return anthropic_ok("claude 回复")
        assert request.url.path.endswith("/chat/completions")
        return openai_ok("openai 兼容回复")

    mock_async(monkeypatch, handle)
    claude = asyncio.run(
        ai.call_model("claude", "https://api.anthropic.com", "k", "claude-sonnet-4-5",
                      [{"role": "user", "content": "hi"}])
    )
    assert claude["content"] == "claude 回复"
    for provider, base in (
        ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
        ("qwen", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        ("doubao", "https://ark.cn-beijing.volces.com/api/v3"),
    ):
        result = asyncio.run(
            ai.call_model(provider, base, "k", "m", [{"role": "user", "content": "hi"}])
        )
        assert result["content"] == "openai 兼容回复", provider


# ---------------------------------------------------------------- OpenAI 兼容新服务商：模型列表

@pytest.mark.parametrize(
    "provider,base",
    [
        ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
        ("qwen", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        ("doubao", "https://ark.cn-beijing.volces.com/api/v3"),
    ],
)
def test_fetch_models_openai_compat_providers(monkeypatch, provider, base):
    def handle(request):
        assert request.url.path.endswith("/models")
        assert request.headers["Authorization"] == "Bearer mock-key"
        return httpx.Response(200, json={"data": [{"id": "model-a"}, {"id": "model-b"}]})

    mock_async(monkeypatch, handle)
    result = asyncio.run(ai.fetch_models(base, "mock-key", provider))
    assert result == ["model-a", "model-b"]


def test_fetch_models_openai_compat_key_error(monkeypatch):
    mock_async(monkeypatch, lambda r: httpx.Response(401, json={"error": "bad key"}))
    result = asyncio.run(
        ai.fetch_models("https://dashscope.aliyuncs.com/compatible-mode/v1", "bad", "qwen")
    )
    assert not result and result.error["code"] == "AI_KEY_INVALID"


# ---------------------------------------------------------------- 火山方舟占位复用为适配器

def test_call_ark_adapter_reuses_openai_compat_path(monkeypatch):
    seen = {}

    def handle(request):
        seen["url"] = str(request.url)
        payload = json.loads(request.content)
        seen["model"] = payload["model"]
        assert request.headers["Authorization"] == "Bearer volc-mock-key"
        return openai_ok("方舟回复")

    mock_async(monkeypatch, handle)
    settings = Settings(
        _env_file=None,
        volc_api_key="volc-mock-key",
        volc_model="ep-123",
        volc_base_url="https://ark.cn-beijing.volces.com/api/v3",
    )
    assert settings.ai_enabled is True
    result = asyncio.run(ai.call_ark(settings, [{"role": "user", "content": "hi"}]))
    assert result == "方舟回复"
    assert seen["url"].endswith("/chat/completions")
    assert seen["model"] == "ep-123"


def test_stream_ark_adapter_reuses_openai_compat_path(monkeypatch):
    data = (
        'data: {"choices": [{"delta": {"content": "方舟流式"}}]}\n\n'
        "data: [DONE]\n\n"
    )

    def handle(request):
        assert request.url.path.endswith("/chat/completions")
        return httpx.Response(200, text=data, headers={"content-type": "text/event-stream"})

    mock_async(monkeypatch, handle)
    settings = Settings(
        _env_file=None,
        volc_api_key="volc-mock-key",
        volc_model="ep-123",
        volc_base_url="https://ark.cn-beijing.volces.com/api/v3",
    )

    async def read():
        return [c async for c in ai.stream_ark(settings, [{"role": "user", "content": "hi"}])]

    assert asyncio.run(read())[0]["delta"] == "方舟流式"


# ---------------------------------------------------------------- HTTP：保存自动探测能力

def test_save_key_auto_detects_capabilities(client, friend):  # noqa: F811
    r = client.put(
        "/api/v1/ai/key",
        headers=friend,
        json={"provider": "claude", "model": "claude-sonnet-4-5",
              "api_key": "sk-ant-test-key-12345678"},
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["supports_tools"] is False  # Claude 自动探测：工具不支持
    assert data["supports_images"] is True
    r = client.put(
        "/api/v1/ai/key",
        headers=friend,
        json={"provider": "deepseek", "model": "deepseek-chat",
              "api_key": "sk-deepseek-test-key-12345678"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["supports_tools"] is True
    assert r.json()["data"]["supports_images"] is False


def test_save_key_manual_image_override_still_allowed(client, friend):  # noqa: F811
    r = client.put(
        "/api/v1/ai/key",
        headers=friend,
        json={"provider": "deepseek", "model": "deepseek-chat",
              "api_key": "sk-deepseek-test-key-12345678", "supports_images": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["supports_images"] is True


def test_save_custom_key_defaults_to_all_capabilities(client, friend):  # noqa: F811
    r = client.put(
        "/api/v1/ai/key",
        headers=friend,
        json={"provider": "custom", "base_url": "https://api.deepseek.com/v1",
              "model": "vendor-model-a", "api_key": "sk-custom-test-key-12345678"},
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["supports_tools"] is True
    assert data["supports_images"] is True


# ---------------------------------------------------------------- HTTP：Claude 对话与工具口径

def test_claude_chat_works_without_tools(client, friend, monkeypatch):  # noqa: F811
    client.put(
        "/api/v1/ai/key",
        headers=friend,
        json={"provider": "claude", "model": "claude-sonnet-4-5",
              "api_key": "sk-ant-test-key-12345678"},
    )
    mock_async(monkeypatch, lambda r: anthropic_ok("Claude 真实回答"))
    r = client.post(
        "/api/v1/ai/chat", headers=friend, json={"content": "讲一下极限的定义"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["reply"] == "Claude 真实回答"


def test_claude_chat_stream_works(client, friend, monkeypatch):  # noqa: F811
    client.put(
        "/api/v1/ai/key",
        headers=friend,
        json={"provider": "claude", "model": "claude-sonnet-4-5",
              "api_key": "sk-ant-test-key-12345678"},
    )
    sse = (
        'event: message_start\ndata: {"type": "message_start", "message": {"usage": {"input_tokens": 3, "output_tokens": 0}}}\n\n'
        'event: content_block_delta\ndata: {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Claude 流式回答"}}\n\n'
        'event: message_delta\ndata: {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 5}}\n\n'
        'event: message_stop\ndata: {"type": "message_stop"}\n\n'
    )

    def handle(request):
        assert request.url.path == "/v1/messages"
        return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})

    mock_async(monkeypatch, handle)
    r = client.post(
        "/api/v1/ai/chat/stream", headers=friend, json={"content": "讲一下极限的定义"},
    )
    assert r.status_code == 200, r.text
    assert "Claude 流式回答" in r.text


def test_claude_tools_rejected_with_clear_message(client, friend):  # noqa: F811
    client.put(
        "/api/v1/ai/key",
        headers=friend,
        json={"provider": "claude", "model": "claude-sonnet-4-5",
              "api_key": "sk-ant-test-key-12345678"},
    )
    r = client.post(
        "/api/v1/ai/chat",
        headers=friend,
        json={"content": "总结今天", "use_tools": True},
    )
    assert r.status_code == 400, r.text
    assert "Claude" in r.text and "工具" in r.text


def test_models_endpoint_claude_lists_models(client, friend, monkeypatch):  # noqa: F811
    def handle(request):
        assert request.url.host == "api.anthropic.com"
        assert request.url.path == "/v1/models"
        return httpx.Response(200, json={"data": [{"id": "claude-sonnet-4-5"}]})

    mock_async(monkeypatch, handle)
    r = client.post(
        "/api/v1/ai/models",
        headers=friend,
        json={"provider": "claude", "api_key": "sk-ant-test-key-12345678",
              "force_refresh": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["models"] == ["claude-sonnet-4-5"]


def test_models_endpoint_gemini_key_error_surfaces_as_fallback(client, friend, monkeypatch):  # noqa: F811
    mock_async(monkeypatch, lambda r: httpx.Response(401, json={"error": "bad key"}))
    r = client.post(
        "/api/v1/ai/models",
        headers=friend,
        json={"provider": "gemini", "api_key": "bad-key", "force_refresh": True},
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["fallback"] is True
    assert data["error"]["code"] == "AI_KEY_INVALID"


# ---------------------------------------------------------------- 出口校验

def test_production_accepts_new_providers(monkeypatch):
    from app.services.outbound import validate_ai_base

    def public_dns(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ("93.184.216.34", port))]

    monkeypatch.setattr(socket, "getaddrinfo", public_dns)
    settings = Settings(_env_file=None, environment="production")
    for url in (
        "https://api.anthropic.com",
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "https://ark.cn-beijing.volces.com/api/v3",
        "https://www.678api.com/v1",
    ):
        assert validate_ai_base(settings, url)
