"""Deployment-configured, non-production NewAPI preview transport."""

import time
from threading import BoundedSemaphore
from urllib.parse import urlsplit

import httpx

from .ai_providers import ProviderError
from .ai_relay_sse import RelaySSEError, read_relay_sse

_MAX_LINE = 128 * 1024
_PREVIEW_CONNECTIONS = BoundedSemaphore(4)


def preview_selected(settings, connection_id):
    return bool(
        settings.ai_relay_preview_connection_id
        and connection_id == settings.ai_relay_preview_connection_id
    )


def make_preview(settings, user_id):
    if (
        settings.environment not in {"development", "test", "staging"}
        or not settings.ai_isolated_free_enabled
        or user_id != settings.ai_relay_preview_user_id
        or not settings.ai_relay_preview_api_key.get_secret_value()
    ):
        raise ProviderError("upstream_unavailable")
    url = urlsplit(settings.ai_relay_preview_base_url)
    if (
        not url.hostname
        or url.username is not None
        or url.password is not None
        or url.query
        or url.fragment
        or url.path.rstrip("/") != "/v1"
        or not (url.scheme == "https" or (url.scheme == "http" and url.hostname == "127.0.0.1"))
    ):
        raise ProviderError("upstream_unavailable")
    return RelayPreview(settings)


def _lines(response, deadline):
    buf = bytearray()
    for chunk in response.iter_raw():
        if time.monotonic() >= deadline:
            raise ProviderError("upstream_timeout")
        for index, part in enumerate(chunk.split(b"\n")):
            if index:
                yield bytes(buf) + b"\n"
                buf.clear()
            if len(buf) + len(part) > _MAX_LINE:
                raise ProviderError("response_too_large")
            buf.extend(part)
    if buf:
        yield bytes(buf)


class RelayPreview:
    def __init__(self, settings):
        self.settings = settings
        self.url = settings.ai_relay_preview_base_url.rstrip("/") + "/chat/completions"
        self.key = settings.ai_relay_preview_api_key.get_secret_value()
        self.generation_timeout = settings.ai_relay_preview_generation_timeout_seconds
        self.read_timeout = settings.ai_relay_preview_read_timeout_seconds

    def stream_text(self, model, messages, max_output, *, on_delta, on_request_id):
        if not _PREVIEW_CONNECTIONS.acquire(blocking=False):
            raise ProviderError("upstream_rate_limited")
        try:
            return self._stream_text(
                model, messages, max_output, on_delta=on_delta, on_request_id=on_request_id
            )
        finally:
            _PREVIEW_CONNECTIONS.release()

    def _stream_text(self, model, messages, max_output, *, on_delta, on_request_id):
        deadline = time.monotonic() + self.generation_timeout
        headers = {
            "Authorization": "Bearer " + self.key,
            "Accept": "text/event-stream",
            "Accept-Encoding": "identity",
        }
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_output,
            "stream": True,
            "stream_options": {"include_usage": True},
        }

        held = ""

        def emit(text):
            nonlocal held
            data = held + text
            if self.key in data:
                raise ProviderError("upstream_protocol_error")
            # Do not emit a credential even when it straddles SSE boundaries.
            size = min(len(self.key) - 1, len(data))
            while size and not data.endswith(self.key[:size]):
                size -= 1
            if size:
                if data[:-size]:
                    on_delta(data[:-size])
                held = data[-size:]
            else:
                on_delta(data)
                held = ""

        try:
            timeout = httpx.Timeout(
                min(self.generation_timeout, self.read_timeout),
                connect=min(12, self.generation_timeout),
            )
            with (
                httpx.Client(timeout=timeout, trust_env=False, follow_redirects=False) as client,
                client.stream("POST", self.url, json=payload, headers=headers) as response,
            ):
                ref = response.headers.get("X-Oneapi-Request-Id")
                if (
                    ref
                    and len(ref) <= 128
                    and all(c.isascii() and (c.isalnum() or c in "._:-") for c in ref)
                    and self.key not in ref
                ):
                    on_request_id(ref)
                if response.status_code == 429:
                    raise ProviderError("upstream_rate_limited")
                if response.status_code in {408, 504}:
                    raise ProviderError("upstream_timeout")
                if response.status_code != 200:
                    # 403 can be exhaustion of the internal NewAPI service account.
                    raise ProviderError("upstream_unavailable")
                if (
                    not response.headers.get("Content-Type", "").lower().split(";", 1)[0].strip()
                    == "text/event-stream"
                ):
                    raise ProviderError("upstream_protocol_error")
                result = read_relay_sse(
                    _lines(response, deadline), on_delta=emit, expected_model=model
                )
                if held:
                    on_delta(held)
                # NewAPI may synthesize usage. Until a matching usage source is
                # verified separately, this path never settles paid user credits.
                return result.content, None, None, result.truncated, result.served_model
        except httpx.TimeoutException:
            raise ProviderError("upstream_timeout") from None
        except httpx.TransportError:
            raise ProviderError("upstream_incomplete") from None
        except RelaySSEError as error:
            code = error.code
            raise ProviderError(
                code
                if code
                in {
                    "upstream_model_mismatch",
                    "upstream_output_limit",
                    "response_too_large",
                    "upstream_protocol_error",
                }
                else "upstream_incomplete"
            ) from None
