"""In-memory, server-selected upstream responses; never contact a relay."""
import asyncio

import httpx
import pytest

from app.errors import ApiError
from app.routers.ai import run_trace
from app.services import ai
from app.services.ai_stream import response_request_id

KEY = "fixture-only-secret"
REF = "relay-fixture-42"
DELTA = 'data: {"choices":[{"delta":{"content":"hello"}}]}\n\n'
END = 'data: {"choices":[{"finish_reason":"stop","delta":{}}]}\n\ndata: [DONE]\n\n'


@pytest.mark.parametrize(("status", "wire"), [(200, DELTA + END), (503, ""), (200, DELTA)])
def test_internal_reference_crosses_success_http_error_and_partial_eof(monkeypatch, status, wire):
    original = httpx.AsyncClient
    transport = httpx.MockTransport(lambda _: httpx.Response(
        status, text=wire, headers={"X-Oneapi-Request-Id": REF}))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=transport, **kw))

    async def check():
        frames = []
        try:
            async for frame in ai.stream_openai_compat("https://fixture.invalid", KEY, {}):
                frames.append(frame)
        except ApiError as error:
            assert status != 200 or wire == DELTA
            assert REF not in str(error) and KEY not in str(error)
            if wire == DELTA:
                assert frames == [{"delta": "hello"}]
            observation = error.observation
        else:
            assert wire.endswith(END)
            observation = frames[-1]
        assert observation["provider_request_id"] == REF
        assert REF not in run_trace("internal-run", "succeeded", result=observation)
        assert observation["prompt_tokens"] is None and observation["completion_tokens"] is None

    asyncio.run(check())


def test_newapi_reference_is_last_resort_and_never_inferred():
    def ref(headers):
        return response_request_id(httpx.Headers(headers), KEY)
    for value in ("x" * 129, "private value", KEY, "p," + REF):
        assert ref({"X-Oneapi-Request-Id": value}) is None
    assert ref({"X-Oneapi-Request-Id": "r" * 128}) == "r" * 128
    assert ref({"trace-id": "existing", "X-Oneapi-Request-Id": REF}) == "existing"
    assert ref({"X-Client-Request-Id": "do-not-use"}) is None



@pytest.mark.parametrize("caller", [ai.call_openai, ai.call_anthropic])
@pytest.mark.parametrize(("status", "has_ref"), [(403, True), (503, True), (503, False), (0, False), (200, True)])
def test_nonstream_failure_never_reads_error_body_or_invents_reference(monkeypatch, caller, status, has_ref):
    reads = []
    class Wire(httpx.AsyncByteStream):
        async def __aiter__(self):
            reads.append(True)
            raise httpx.ReadError("simulated wire break")
            yield b""  # makes this an async iterator
    def handle(request):
        if status == 0:
            raise httpx.ConnectError("simulated connection failure")
        return httpx.Response(status, headers={"X-Oneapi-Request-Id": REF} if has_ref else {}, stream=Wire())
    cls = httpx.AsyncClient
    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: cls(transport=transport, **kw))
    with pytest.raises(ApiError) as failure:
        asyncio.run(caller("https://fixture.invalid", KEY, "synthetic", []))
    error = failure.value
    assert error.status == 502 and error.observation["provider_request_id"] == (REF if has_ref else None)
    assert error.observation["prompt_tokens"] is error.observation["completion_tokens"] is None
    assert bool(reads) == (status == 200)
    assert REF not in str(error) and error.detail == "" and error.data is None
