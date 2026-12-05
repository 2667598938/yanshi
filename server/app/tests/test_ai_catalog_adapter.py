import asyncio

import httpx
import pytest

from app.services import ai


BASE = "https://catalog.example/v1"


def fetch(handler, provider=None, base=BASE):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), follow_redirects=True,
        ) as client:
            result = await ai.fetch_models(base, "private-test-key", provider, client=client)
            assert not client.is_closed
            return result

    return asyncio.run(run())


@pytest.mark.parametrize("reflected_field", ["id", "version", "cursor"])
def test_catalog_drops_reflected_credentials_before_storage_or_pagination(reflected_field):
    calls = []

    def handle(request):
        calls.append(request.url)
        model = {"id": "regular-model"}
        payload = {"data": [model]}
        if reflected_field == "cursor":
            payload.update(has_more=True, next_cursor="page-private-test-key")
        else:
            model[reflected_field] = "model-private-test-key"
        return httpx.Response(200, json=payload)

    result = fetch(handle)
    assert len(calls) == 1
    assert result.error["code"] == "AI_UPSTREAM_PROTOCOL"
    assert not result and not result.entries and not result.details


@pytest.mark.parametrize(("param", "cursor_field"), [
    ("after", "last_id"), ("cursor", "next_cursor"),
])
def test_openai_pages_keep_versioned_entries_and_legacy_projection(param, cursor_field):
    requests = []

    def handle(request):
        assert request.url.host == "catalog.example"
        assert request.url.path == "/v1/models"
        assert request.headers["Authorization"] == "Bearer private-test-key"
        assert request.headers["Accept-Encoding"] == "identity"
        requests.append(request.url.params.get(param))
        if len(requests) == 1:
            return httpx.Response(200, json={
                "data": [{
                    "id": "vendor/model", "revision": "2025-01", "context_length": 32000,
                    "capabilities": {"vision": True, "tools": False, "custom": True},
                }],
                "has_more": True,
                cursor_field: "vendor/model",
            })
        return httpx.Response(200, json={
            "data": [
                {"id": "vendor/model", "version": "2025-01", "supports_vision": False},
                {"id": "vendor/model", "revision": 2, "supports_audio": True},
                {"id": "vendor/model", "capabilities": {"cache": False, "usage": "unknown"}},
                {"id": "other-model", "capabilities": {"function_calling": True}},
            ],
            "has_more": False,
        })

    result = fetch(handle)
    assert result.error is None
    assert requests == [None, "vendor/model"]
    assert result == ["vendor/model", "other-model"]
    assert result.details[0] == {
        "id": "vendor/model", "context_length": 32000, "supports_images": True, "supports_tools": False,
    }
    assert result.entries == [
        {
            "upstream_model_id": "vendor/model", "upstream_version": "2025-01",
            "declared_capabilities": {"vision": True, "tools": False}, "context_limit": 32000,
        },
        {
            "upstream_model_id": "vendor/model", "upstream_version": "2",
            "declared_capabilities": {"audio": True}, "context_limit": None,
        },
        {
            "upstream_model_id": "vendor/model", "upstream_version": "",
            "declared_capabilities": {"cache": False}, "context_limit": None,
        },
        {
            "upstream_model_id": "other-model", "upstream_version": "",
            "declared_capabilities": {"tools": True}, "context_limit": None,
        },
    ]


def test_anthropic_defaults_remain_legacy_only():
    def handle(request):
        assert request.url.path == "/v1/models"
        assert request.url.params["limit"] == "100"
        assert request.headers["x-api-key"] == "private-test-key"
        assert request.headers["anthropic-version"] == ai.ANTHROPIC_VERSION
        return httpx.Response(200, json={"data": [{"id": "claude-model"}]})

    result = fetch(handle, "claude", "https://catalog.example")
    assert result.details[0]["supports_images"] is True
    assert result.details[0]["supports_tools"] is False
    assert result.entries[0]["declared_capabilities"] == {}


@pytest.mark.parametrize(("status", "code"), [
    (401, "AI_KEY_INVALID"),
    (402, "AI_NO_QUOTA"),
    (403, "AI_PERMISSION_DENIED"),
    (404, "AI_NO_MODELS_API"),
    (429, "AI_RATE_LIMITED"),
    (500, "AI_UPSTREAM_ERROR"),
])
def test_second_page_http_failure_is_distinct_and_discards_results(status, code):
    def handle(request):
        if "after" not in request.url.params:
            return httpx.Response(200, json={
                "data": [{"id": "first"}], "has_more": True, "last_id": "first",
            })
        return httpx.Response(status, text="raw-private-error", headers={"Retry-After": "42"})

    result = fetch(handle)
    assert result.error["code"] == code
    assert not result and result.entries == [] and result.details == []
    assert "raw-private-error" not in repr(result.error)
    if status == 429:
        assert result.error["retry_after"] == 42


@pytest.mark.parametrize(("cursors", "request_count"), [
    (["one", "two", "one"], 3),
    (["https://another.example/models"], 1),
    ([None], 1),
])
def test_nonadvancing_or_external_cursor_discards_catalog(cursors, request_count):
    seen = []

    def handle(request):
        seen.append(str(request.url))
        cursor = cursors[len(seen) - 1]
        return httpx.Response(200, json={
            "data": [{"id": f"model-{len(seen)}"}], "has_more": True, "next_cursor": cursor,
        })

    result = fetch(handle)
    assert result.error["code"] == "AI_CATALOG_INCOMPLETE"
    assert len(seen) == request_count and not result.entries
    assert all(url.startswith(BASE) for url in seen)


def test_injected_client_does_not_follow_redirects():
    requests = []

    def handle(request):
        requests.append(request.url)
        return httpx.Response(302, headers={"Location": "https://another.example/models"})

    assert fetch(handle).error["code"] == "AI_UPSTREAM_ERROR"
    assert len(requests) == 1
    assert requests[0].host == "catalog.example"


@pytest.mark.parametrize(("limit_name", "limit", "requests_expected"), [
    ("CATALOG_MAX_PAGES", 1, 1),
    ("CATALOG_MAX_MODELS", 1, 2),
    ("CATALOG_MAX_PAGE_BYTES", 20, 1),
    ("CATALOG_MAX_TOTAL_BYTES", 95, 2),
])
def test_catalog_limits_discard_partial_results(monkeypatch, limit_name, limit, requests_expected):
    monkeypatch.setattr(ai, limit_name, limit)
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(200, json={
            "data": [{"id": f"model-{len(requests)}"}],
            "has_more": len(requests) == 1,
            "last_id": "next-page",
        })

    result = fetch(handle)
    assert len(requests) == requests_expected
    assert result.error["code"] == "AI_CATALOG_INCOMPLETE"
    assert not result and result.entries == []


def test_response_body_is_streamed_and_closed_after_byte_limit(monkeypatch):
    class Body(httpx.AsyncByteStream):
        chunks_read = 0
        closed = False

        async def __aiter__(self):
            for _ in range(10):
                self.chunks_read += 1
                yield b" " * 16

        async def aclose(self):
            self.closed = True

    monkeypatch.setattr(ai, "CATALOG_MAX_PAGE_BYTES", 24)
    body = Body()
    result = fetch(lambda request: httpx.Response(200, stream=body))
    assert result.error["code"] == "AI_CATALOG_INCOMPLETE"
    assert body.chunks_read == 2 and body.closed


@pytest.mark.parametrize(("response", "code"), [
    ({"data": []}, "AI_MODELS_EMPTY"),
    ({"unexpected": []}, "AI_UPSTREAM_PROTOCOL"),
    ({"data": [{"id": "model"}], "has_more": "false"}, "AI_UPSTREAM_PROTOCOL"),
])
def test_empty_and_malformed_catalogs_are_distinct(response, code):
    assert fetch(lambda request: httpx.Response(200, json=response)).error["code"] == code


def test_timeout_is_distinct_from_protocol_failure():
    def timed_out(request):
        raise httpx.ReadTimeout("raw-private-error", request=request)

    assert fetch(timed_out).error["code"] == "AI_UPSTREAM_TIMEOUT"
    assert fetch(lambda request: httpx.Response(200, content=b"{")).error["code"] == "AI_UPSTREAM_PROTOCOL"
