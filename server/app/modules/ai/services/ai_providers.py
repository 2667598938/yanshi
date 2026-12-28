"""Platform provider adapters. The validated IP is the socket destination."""

import base64
import http.client
import ipaddress
import json
import logging
import re
import socket
import ssl
import time
from functools import partial
from io import BufferedReader, RawIOBase
from urllib.parse import urlencode, urlsplit

from app.config import DEFAULT_AI_GENERATION_TIMEOUT
from app.errors import ApiError
from app.infra.services.images import solid_image

from . import ai_litellm

_LOGGER = logging.getLogger("yanshi.ai")


_HOST = re.compile(
    r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?",
    re.ASCII,
)
_PATH = re.compile(r"(?:/[A-Za-z0-9_.~-]+)*/?", re.ASCII)
_SPECIAL_V6 = tuple(
    map(ipaddress.ip_network, ("64:ff9b::/96", "64:ff9b:1::/48", "2001::/32", "2002::/16"))
)
_TIMEOUT = 12
_MAX_RESPONSE = 2 * 1024 * 1024
_MAX_CATALOG = 10000


class ProviderError(Exception):
    """Only fixed error codes are exposed outside the adapter."""


class BeforeSendError(ProviderError):
    """DNS or connect failed before any HTTP request bytes could be sent."""


def normalize_base_url(value):
    try:
        url = urlsplit(value)
        host = url.hostname
        if (
            value != value.strip()
            or any(ord(c) <= 32 or ord(c) == 127 for c in value)
            or "?" in value
            or "#" in value
            or url.scheme != "https"
            or not host
            or not _HOST.fullmatch(host)
            or url.netloc.lower() not in (host, f"{host}:443")
            or host.endswith((".localhost", ".local", ".internal", ".test", ".invalid", ".onion"))
            or not _PATH.fullmatch(url.path)
            or any(segment in (".", "..") for segment in url.path.split("/"))
        ):
            raise ValueError
    except ValueError:
        raise ApiError(400, 40021, "供应商地址必须是公网 HTTPS API 地址") from None
    return f"https://{host}{url.path.rstrip('/')}"


def public_addresses(host):
    records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    if not records:
        raise ProviderError("dns_failed")
    for family, _, _, _, address in records:
        ip = ipaddress.ip_address(address[0])
        if (
            not ip.is_global
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_unspecified
            or (
                ip.version == 6
                and (
                    ip.is_site_local
                    or ip.ipv4_mapped is not None
                    or address[3] != 0
                    or any(ip in net for net in _SPECIAL_V6)
                )
            )
        ):
            raise ProviderError("blocked_address")
        if family not in (socket.AF_INET, socket.AF_INET6):
            raise ProviderError("blocked_address")
    return [(family, address) for family, _, _, _, address in records]


def _proxy_address(value):
    if not value:
        return None
    try:
        url = urlsplit(value)
        if (
            url.scheme != "http"
            or not url.hostname
            or url.username is not None
            or url.password is not None
            or url.path not in ("", "/")
            or url.port == 0
            or "?" in value
            or "#" in value
            or any(ord(char) <= 32 for char in value)
        ):
            raise ValueError
        return url.hostname, url.port or 80
    except ValueError:
        raise ProviderError("invalid_egress_proxy") from None


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, *, timeout, context, proxy=None):
        super().__init__(host, timeout=timeout, context=context)
        self.proxy = proxy

    def _proxy_socket(self, ip, timeout, deadline):
        # Only the validated numeric destination is sent in CONNECT. The vendor
        # hostname, credentials and HTTP request are handled by the TLS client.
        tunnel = http.client.HTTPConnection(*self.proxy, timeout=timeout)
        tunnel.response_class = partial(_deadline_response, deadline=deadline)
        authority = f"[{ip}]:443" if ":" in ip else f"{ip}:443"
        tunnel.set_tunnel(ip, 443, headers={"Host": authority})
        try:
            tunnel.connect()
            sock, tunnel.sock = tunnel.sock, None
            return sock
        finally:
            tunnel.close()

    def connect(self):
        deadline = time.monotonic() + self.timeout
        try:
            addresses = public_addresses(self.host)
        except socket.gaierror:
            raise BeforeSendError("dns_failed") from None
        except ProviderError as exc:
            if str(exc) == "dns_failed":
                raise BeforeSendError("dns_failed") from None
            raise
        for family, address in addresses:
            sock = None
            try:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError
                if self.proxy:
                    sock = self._proxy_socket(address[0], remaining, deadline)
                else:
                    sock = socket.socket(family, socket.SOCK_STREAM, socket.IPPROTO_TCP)
                    sock.settimeout(remaining)
                    sock.connect(address)
                sock.settimeout(max(0.001, deadline - time.monotonic()))
                self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
                return
            except OSError:
                if sock is not None:
                    sock.close()
                if time.monotonic() >= deadline:
                    # Still inside connect(). No supplier HTTP bytes have been sent.
                    raise BeforeSendError("upstream_timeout") from None
        raise BeforeSendError("connect_failed")


class _DeadlineReader(RawIOBase):
    def __init__(self, sock, deadline):
        super().__init__()
        self._sock = sock
        self._raw = sock.makefile("rb", buffering=0)
        self._deadline = deadline

    def readable(self):
        return True

    def readinto(self, buffer):
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        self._sock.settimeout(remaining)
        return self._raw.readinto(buffer)

    def close(self):
        self._raw.close()
        super().close()


class _ResponseSocket:
    def __init__(self, sock, deadline):
        self._sock = sock
        self._deadline = deadline

    def makefile(self, mode):
        return BufferedReader(_DeadlineReader(self._sock, self._deadline))


def _deadline_response(sock, *, deadline, **kwargs):
    return http.client.HTTPResponse(_ResponseSocket(sock, deadline), **kwargs)


def _unique_fields(pairs):
    # Compare decoded names within each object, including escaped spellings.
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate provider field")
    return fields


def _decode_provider_json(raw):
    return json.loads(raw, object_pairs_hook=_unique_fields)


def _http_error(response, *, details=None):
    status = response.status
    if status in (401, 403):
        return "upstream_access_denied"
    if status == 404:
        return "upstream_not_found"
    if status == 429:
        return "upstream_rate_limited"
    if status in (408, 504):
        return "upstream_timeout"
    if status >= 500:
        return "upstream_unavailable"
    if status == 413:
        return "upstream_input_limit"
    if status in (400, 422):
        # Some compatible APIs only describe context overflow in the message.
        # Inspect a bounded body and return only our own fixed error codes.
        try:
            body = _decode_provider_json(response.read(8192))
        except (ValueError, RecursionError):
            return "upstream_http_error"
        error = body.get("error", body) if isinstance(body, dict) else None
        if isinstance(error, dict):
            if details is not None:
                # Only fixed diagnostic vocabulary leaves this boundary. Vendor
                # messages and codes may echo credentials or request content.
                text = " ".join(
                    value.casefold()
                    for key in ("code", "type", "message")
                    if isinstance(value := error.get(key), str)
                )
                if error.get("code") == "InvalidParameter":
                    text += " invalid_parameter"
                details["terms"] = tuple(
                    term
                    for term in (
                        "image",
                        "image_url",
                        "base64",
                        "media_type",
                        "content",
                        "vision",
                        "unsupported",
                        "not supported",
                        "invalid_request_error",
                        "invalid_parameter",
                        "max_tokens",
                        "max_completion_tokens",
                        "thinking",
                    )
                    if term in text
                )
            markers = ("context_length_exceeded", "context_window_exceeded", "prompt_too_long")
            message = error.get("message")
            if error.get("code") in markers or error.get("type") in markers:
                return "upstream_input_limit"
            if isinstance(message, str) and any(
                marker in message.lower()
                for marker in (
                    "maximum context length",
                    "prompt is too long",
                    "exceeds the context window",
                )
            ):
                return "upstream_input_limit"
    return "upstream_http_error"


def _http_exception(response):
    details = {}
    error = ProviderError(_http_error(response, details=details))
    if type(response.status) is int and 100 <= response.status <= 599:
        error.http_status = response.status
    error.diagnostic_terms = details.get("terms", ())
    return error


def _response_request_id(response):
    """Resolve aliases before any callback, including for failed requests."""
    primary = response.getheader("request-id")
    alternate = response.getheader("x-request-id")
    if primary is not None and alternate is not None and primary != alternate:
        # Identifiers are opaque. Never select a preferred ID for reconciliation.
        return None
    return primary if primary is not None else alternate


def request_json(
    base_url,
    method,
    suffix,
    headers,
    payload=None,
    *,
    timeout=_TIMEOUT,
    proxy_url="",
    on_request_id=None,
):
    url = urlsplit(normalize_base_url(base_url))
    deadline = time.monotonic() + timeout
    client = PinnedHTTPSConnection(
        url.hostname,
        timeout=min(_TIMEOUT, timeout),
        context=ssl.create_default_context(),
        proxy=_proxy_address(proxy_url),
    )
    client.response_class = partial(_deadline_response, deadline=deadline)
    try:
        body = json.dumps(payload, ensure_ascii=True).encode() if payload is not None else None
        client.request(method, url.path + suffix, body=body, headers=headers)
        with client.getresponse() as response:
            request_id = _response_request_id(response)
            if request_id and on_request_id is not None:
                on_request_id(request_id)
            if response.status != 200:
                raise _http_exception(response)
            buffer = bytearray()
            while not response.isclosed() and len(buffer) <= _MAX_RESPONSE:
                chunk = response.read1(min(65536, _MAX_RESPONSE + 1 - len(buffer)))
                if not chunk:
                    break
                buffer.extend(chunk)
            if len(buffer) > _MAX_RESPONSE:
                raise ProviderError("response_too_large")
            value = _decode_provider_json(buffer)
            if not isinstance(value, dict):
                raise ProviderError("upstream_protocol_error")
            return value, request_id
    except socket.gaierror:
        raise ProviderError("dns_failed") from None
    except TimeoutError:
        raise ProviderError("upstream_timeout") from None
    except (ValueError, http.client.HTTPException, OSError, RecursionError):
        raise ProviderError("upstream_protocol_error") from None
    finally:
        client.close()


def _is_error_envelope(response):
    return (
        response.get("type") == "error"
        or response.get("error") is not None
        or response.get("success") is False
        or response.get("errorType") == "REQUEST_REJECTED"
        or response.get("code") == "InvalidParameter"
    )


def _single_choice(choices):
    """A single requested answer cannot be attributed aggregate multi-answer usage."""
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        raise ProviderError("upstream_protocol_error")
    choice = choices[0]
    index = choice.get("index", 0)
    if type(index) is not int or index != 0:
        raise ProviderError("upstream_protocol_error")
    return choice


def _check_envelope(response):
    # As for SSE, a 200 response can still be an error. Never forward its text.
    if _is_error_envelope(response):
        raise ProviderError("upstream_protocol_error")


def _image_data():
    data = solid_image((32, 32), (255, 0, 0), "PNG")
    return base64.b64encode(data).decode("ascii")


_TOOL_NAME = "record_probe"
_TOOL_SCHEMA = {
    "type": "object",
    "properties": {"result": {"type": "string", "enum": ["verified"]}},
    "required": ["result"],
    "additionalProperties": False,
}
_SNAPSHOT_SUFFIX = re.compile(r"[-:.@][0-9]{2,8}(?:[-_.][0-9]{1,6})*")


def _model_matches(requested, returned):
    """Whether the model named by the upstream is the one that was requested.

    A dated snapshot of the requested model (``gpt-4o-mini-2024-07-18``) still identifies it.
    Another model, or a sibling variant such as ``glm-5.3-flashx`` in place of ``glm-5.3``, does not.
    An upstream that names no model is not reported as a mismatch.
    """
    if not isinstance(returned, str) or not returned.strip():
        return True
    requested, returned = requested.strip().casefold(), returned.strip().casefold()
    if requested == returned:
        return True
    return returned.startswith(requested) and bool(
        _SNAPSHOT_SUFFIX.fullmatch(returned[len(requested) :])
    )


def _directory_hints(item):
    # Explicit, allowlisted metadata only. Never infer from names or persist raw catalog JSON.
    aliases = {
        "text": "text",
        "tools": "tools",
        "tool_use": "tools",
        "function_calling": "tools",
        "vision": "vision",
        "image_input": "vision",
        "reasoning": "reasoning",
        "thinking": "reasoning",
        "stream_text": "stream_text",
        "streaming": "stream_text",
    }
    hints = set()
    caps = item.get("capabilities")
    if isinstance(caps, dict):
        for key, value in caps.items():
            if key in aliases and (
                value is True or (isinstance(value, dict) and value.get("supported") is True)
            ):
                hints.add(aliases[key])
    elif isinstance(caps, list):
        hints.update(aliases[key] for key in caps if isinstance(key, str) and key in aliases)
    inputs = item.get("input_modalities")
    if isinstance(inputs, list) and "image" in inputs:
        hints.add("vision")
    outputs = item.get("output_modalities")
    if isinstance(outputs, list) and "text" in outputs:
        hints.add("text")
    return sorted(hints)


class Provider:
    def __init__(
        self,
        protocol,
        base_url,
        key,
        *,
        generation_timeout=DEFAULT_AI_GENERATION_TIMEOUT,
        proxy_url="",
        request_profile="standard",
    ):
        self.base_url = base_url
        self.key = key
        self.require_model_match = False
        self.proxy_url = proxy_url
        self.generation_timeout = generation_timeout
        self.anthropic = protocol == "anthropic"
        if request_profile not in {
            "standard",
            "completion_tokens",
            "completion_tokens_no_thinking",
        } or (self.anthropic and request_profile != "standard"):
            raise ProviderError("invalid_request_profile")
        self.request_profile = request_profile
        self.headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.anthropic:
            self.headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
        else:
            self.headers["Authorization"] = f"Bearer {key}"

    def discover(self):
        self.directory_hints = {}
        models = {}
        cursor = None
        seen = set()
        deadline = time.monotonic() + 30
        while True:
            timeout = min(_TIMEOUT, deadline - time.monotonic())
            if timeout <= 0:
                raise ProviderError("upstream_timeout")
            query = "?" + urlencode({"after_id": cursor}) if cursor else ""
            page, _ = request_json(
                self.base_url,
                "GET",
                "/models" + query,
                self.headers,
                timeout=timeout,
                proxy_url=self.proxy_url,
            )
            _check_envelope(page)
            items = page.get("data")
            if not isinstance(items, list):
                raise ProviderError("upstream_protocol_error")
            for item in items:
                if not isinstance(item, dict):
                    raise ProviderError("upstream_protocol_error")
                model_id = item.get("id")
                if (
                    not isinstance(model_id, str)
                    or not re.fullmatch(r"[^\x00-\x20\x7f]{1,200}", model_id)
                    or self.key in model_id
                ):
                    continue
                models[model_id] = model_id[:100]
                self.directory_hints[model_id] = _directory_hints(item)
            if len(models) > _MAX_CATALOG:
                raise ProviderError("catalog_too_large")
            if not page.get("has_more"):
                return models
            cursor = page.get("last_id")
            if (
                not self.anthropic
                or not isinstance(cursor, str)
                or len(cursor) > 200
                or not cursor
                or self.key in cursor
                or cursor in seen
                or len(seen) >= 100
            ):
                raise ProviderError("upstream_protocol_error")
            seen.add(cursor)

    def probe(self, model_id, capability, *, max_output_tokens=32):
        if self.key in model_id:
            raise ProviderError("invalid_model_id")
        if capability == "stream_text":
            references = []
            try:
                content, inputs, outputs, truncated, served_model, details = self.stream_text(
                    model_id,
                    [{"role": "user", "content": "Reply with exactly OK."}],
                    max_output_tokens,
                    on_request_id=references.append,
                    timeout=min(60, self.generation_timeout),
                )
            except ProviderError as exc:
                # Even a broken stream may be billed. Keep the validated header
                # available for later supplier-statement reconciliation.
                exc.request_id = references[0] if references else None
                raise
            verified = (
                content.strip().strip(".!").casefold() == "ok"
                and type(inputs) is int
                and inputs > 0
                and type(outputs) is int
                and 0 < outputs <= max_output_tokens
                and not truncated
            )
            return (
                "succeeded" if verified else "failed",
                (inputs, outputs, details),
                references[0] if references else None,
                served_model,
            )
        payload = self._probe_payload(model_id, capability, max_output_tokens=max_output_tokens)
        endpoint = "/messages" if self.anthropic else "/chat/completions"
        # An HTTP error or unreadable body can still have a billable request ID.
        references = []
        response = None
        try:
            response, request_id = request_json(
                self.base_url,
                "POST",
                endpoint,
                self.headers,
                payload,
                timeout=min(60, self.generation_timeout),
                proxy_url=self.proxy_url,
                on_request_id=lambda value: references.append(self._safe_request_id(value)),
            )
            request_id = self._safe_request_id(request_id)
            if request_id and request_id not in references:
                references.append(request_id)
            _check_envelope(response)
            served_model = self._served_model(model_id, response)
        except ProviderError as exc:
            self._failure_evidence(exc, references, response)
            raise
        usage = self._usage(response)
        output_limit = payload.get("max_completion_tokens", payload.get("max_tokens"))
        # Preserve known overrun diagnostics even for malformed choices.
        if usage[1] is not None and usage[1] > output_limit:
            return "truncated", usage, request_id, served_model
        if self.anthropic:
            reason = response.get("stop_reason")
        else:
            try:
                choice = _single_choice(response.get("choices"))
            except ProviderError as exc:
                self._failure_evidence(exc, references, response)
                raise
            reason = choice.get("finish_reason")
        terminal_status = {
            "length": "truncated",
            "max_tokens": "truncated",
            "cancelled": "canceled",
            "canceled": "canceled",
        }
        outcome = terminal_status.get(reason) if isinstance(reason, str) else None
        if outcome is None:
            outcome = "succeeded" if self._capability_verified(response, capability) else "failed"
        if not self._consistent_usage(response, usage):
            error = ProviderError("upstream_protocol_error")
            raise self._failure_evidence(error, references, response)
        elif outcome == "succeeded":
            # Legacy non-streaming endpoints may omit a stop field. An explicit
            # null, filter, abort or a tool handoff for a text prompt is not success.
            if self.anthropic:
                reported = "stop_reason" in response
                allowed = ("end_turn", "stop_sequence") + (
                    ("tool_use",) if capability == "tools" else ()
                )
            else:
                reported = "finish_reason" in choice
                allowed = ("stop",) + (
                    ("tool_calls", "function_call") if capability == "tools" else ()
                )
            if reported and reason not in allowed:
                error = ProviderError("upstream_incomplete")
                raise self._failure_evidence(error, references, response)
            # Reasoning is already included in the total. Never add it a second
            # time or infer a total from the visible text or a partial breakdown.
            if capability == "reasoning" and not (usage[0] and usage[1]):
                error = ProviderError("upstream_protocol_error")
                raise self._failure_evidence(error, references, response)
        return outcome, usage, request_id, served_model

    def _consistent_usage(self, response, usage):
        """Check explicit OpenAI totals without treating absent breakdowns as zero."""
        raw = response.get("usage")
        if self.anthropic or not isinstance(raw, dict):
            return True
        inputs, outputs, details = usage
        if "total_tokens" in raw:
            total = raw["total_tokens"]
            if (
                type(total) is not int
                or inputs is None
                or outputs is None
                or total != inputs + outputs
            ):
                return False
        for section, field, parsed, maximum in (
            ("prompt_tokens_details", "cached_tokens", "cached_input_tokens", inputs),
            ("completion_tokens_details", "reasoning_tokens", "reasoning_tokens", outputs),
        ):
            breakdown = raw.get(section)
            if breakdown is None:
                continue
            if not isinstance(breakdown, dict):
                return False
            if field in breakdown:
                count = details.get(parsed)
                if count is None or maximum is None or count > maximum:
                    return False
        return True

    def _settlement_usage(self, response):
        # Keep diagnostic parsing independent. A conflicting report must not
        # debit credits or release any part of a dispatched free token hold.
        usage = self._usage(response)
        return usage if self._consistent_usage(response, usage) else (None, None, {})

    def _safe_request_id(self, value):
        return (
            value
            if isinstance(value, str)
            and value
            and re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value)
            and self.key not in value
            else None
        )

    def _failure_evidence(self, error, references=(), response=None):
        error.request_id = next(
            (ref for value in references if (ref := self._safe_request_id(value))), None
        ) or self._safe_request_id(getattr(error, "request_id", None))
        if isinstance(response, dict):
            # Counts are provider-reported diagnostics, not a successful wallet
            # result or confirmation of cost at the requested model's rates.
            error.reported_usage = self._usage(response)
            error.http_status = 200
        served = getattr(error, "served_model", None) or (
            response.get("model") if isinstance(response, dict) else None
        )
        if isinstance(served, str):
            served = served.strip()
        if served is not None:
            error.served_model = (
                served
                if isinstance(served, str)
                and re.fullmatch(r"[^\x00-\x20\x7f]{1,200}", served)
                and self.key not in served
                else None
            )
        return error

    def _served_model(self, requested, response):
        """Reject substitution on wallet runs. Administrators can inspect aliases in probes."""
        served = response.get("model")
        if not isinstance(served, str) or not served.strip() or self.key in served:
            return None
        served = served.strip()
        # Never persist a truncated prefix: it could look like the exact requested ID.
        if not re.fullmatch(r"[^\x00-\x20\x7f]{1,200}", served):
            raise ProviderError(
                "upstream_model_mismatch" if self.require_model_match else "upstream_protocol_error"
            )
        if not _model_matches(requested, served):
            if self.require_model_match:
                error = ProviderError("upstream_model_mismatch")
                error.served_model = served
                raise error
            _LOGGER.warning("上游返回的模型标识与请求不一致")
        return served

    def _apply_text_profile(self, payload, *, reasoning=False):
        # Administrator-selected protocol compatibility, independent of vendor,
        # endpoint, credential and model ID. The default preserves legacy clients.
        if self.request_profile != "standard":
            if "max_tokens" in payload:
                payload["max_completion_tokens"] = payload.pop("max_tokens")
            if self.request_profile == "completion_tokens_no_thinking":
                payload["chat_template_kwargs"] = {"enable_thinking": reasoning}
        return payload

    def _render(self, model_id, messages, options, *, probe_png=None, reasoning=False):
        try:
            payload = ai_litellm.render(
                self.anthropic, model_id, messages, options, probe_png=probe_png
            )
        except Exception:
            # SDK exceptions can contain input messages. Keep the boundary opaque.
            raise ProviderError("upstream_protocol_error") from None
        return self._apply_text_profile(payload, reasoning=reasoning)

    def _completion_payload(self, model_id, messages, max_output, *, stream=False):
        options = {"max_tokens": max_output}
        if stream:
            options["stream"] = True
            if not self.anthropic:
                options["stream_options"] = {"include_usage": True}
        return self._render(model_id, messages, options)

    def complete_text(self, model_id, messages, max_output, *, on_request_id=None):
        """Return a complete bounded text response and verifiable token counts."""
        payload = self._completion_payload(model_id, messages, max_output)
        endpoint = "/messages" if self.anthropic else "/chat/completions"
        references = []
        raw = None

        def save_reference(value):
            reference = self._safe_request_id(value)
            if reference and reference not in references:
                references.append(reference)
                if on_request_id is not None:
                    on_request_id(reference)

        try:
            raw, request_id = request_json(
                self.base_url,
                "POST",
                endpoint,
                self.headers,
                payload,
                timeout=self.generation_timeout,
                proxy_url=self.proxy_url,
                on_request_id=save_reference,
            )
            save_reference(request_id)
            _check_envelope(raw)
            served_model = self._served_model(model_id, raw)
            if self.anthropic:
                finish_reason = raw["stop_reason"]
                if finish_reason not in {"end_turn", "stop_sequence", "max_tokens"}:
                    raise ProviderError("upstream_incomplete")
                content = "".join(item["text"] for item in raw["content"] if item["type"] == "text")
            else:
                choice = _single_choice(raw.get("choices"))
                finish_reason = choice["finish_reason"]
                if finish_reason not in {"stop", "length"}:
                    raise ProviderError("upstream_incomplete")
                content = choice["message"]["content"]
            if finish_reason in {"length", "max_tokens"} and content in ("", None):
                raise ProviderError("upstream_output_limit")
            if not isinstance(content, str) or not content.strip() or self.key in content:
                raise ProviderError("upstream_protocol_error")
            inputs, outputs, _ = self._settlement_usage(raw)
            return content, inputs, outputs, finish_reason in {"length", "max_tokens"}, served_model
        except ProviderError as exc:
            self._failure_evidence(exc, references, raw)
            raise
        except (KeyError, IndexError, TypeError):
            error = ProviderError("upstream_protocol_error")
            self._failure_evidence(error, references, raw)
            raise error from None

    def stream_text(
        self,
        model_id,
        messages,
        max_output,
        *,
        on_delta=None,
        on_request_id=None,
        abort=None,
        timeout=None,
    ):
        """Stream a bounded text completion using the same pinned HTTPS transport."""
        from .ai_provider_sse import StreamAbort, anthropic_text, frames, openai_text

        abort = abort or StreamAbort()
        timeout = self.generation_timeout if timeout is None else timeout
        payload = self._completion_payload(model_id, messages, max_output, stream=True)
        if self.anthropic:
            endpoint, parse = "/messages", anthropic_text
        else:
            endpoint, parse = "/chat/completions", openai_text
        try:
            abort.check()
        except ProviderError as exc:
            raise BeforeSendError("upstream_interrupted") from exc
        url = urlsplit(normalize_base_url(self.base_url))
        client = PinnedHTTPSConnection(
            url.hostname,
            timeout=min(_TIMEOUT, timeout),
            context=ssl.create_default_context(),
            proxy=_proxy_address(self.proxy_url),
        )
        client.response_class = partial(_deadline_response, deadline=time.monotonic() + timeout)
        references = []
        try:
            client.request(
                "POST",
                url.path + endpoint,
                body=json.dumps(payload).encode(),
                headers={**self.headers, "Accept": "text/event-stream"},
            )
            abort.bind(client.sock)
            with client.getresponse() as response:
                reference = self._safe_request_id(_response_request_id(response))
                if reference:
                    references.append(reference)
                if reference and on_request_id:
                    on_request_id(reference)
                if response.status != 200:
                    raise _http_exception(response)
                if (
                    response.getheader("Content-Type", "").split(";")[0].strip().lower()
                    != "text/event-stream"
                ):
                    raise ProviderError("upstream_protocol_error")
                return parse(frames(response, abort), self, model_id, on_delta)
        except BeforeSendError:
            # A competing cancellation must not hide proof of non-dispatch.
            raise
        except ProviderError as error:
            self._failure_evidence(error, references)
            abort.check()
            raise
        except socket.gaierror:
            raise self._failure_evidence(ProviderError("dns_failed"), references) from None
        except TimeoutError:
            abort.check()
            raise self._failure_evidence(ProviderError("upstream_timeout"), references) from None
        except (ValueError, TypeError, http.client.HTTPException, OSError, RecursionError):
            abort.check()
            raise self._failure_evidence(
                ProviderError("upstream_protocol_error"), references
            ) from None
        finally:
            abort.unbind()
            client.close()

    def _probe_payload(self, model_id, capability, *, max_output_tokens=32):
        content = "Reply with exactly OK."
        payload = {"max_tokens": max_output_tokens if capability == "text" else 32}
        image = None
        if capability == "vision":
            image = _image_data()
            content = (
                "What is the dominant color of this image? Reply with the English color name only."
            )
        elif capability == "tools":
            content = "Call record_probe with result set to verified."
            payload["tools"] = [
                {"type": "function", "function": {"name": _TOOL_NAME, "parameters": _TOOL_SCHEMA}}
            ]
            payload["tool_choice"] = {"type": "function", "function": {"name": _TOOL_NAME}}
            payload["max_tokens"] = 96
        elif capability == "reasoning":
            content = "A bag holds 8 red and 5 blue marbles. How many choices are there for 2 of the same color?"
            if self.anthropic:
                payload.update(max_tokens=1152, thinking={"type": "enabled", "budget_tokens": 1024})
            else:
                if self.request_profile == "completion_tokens_no_thinking":
                    # Same pair count as the marble problem. Keep the diagnostic
                    # inside its budget without changing ordinary user prompts.
                    content = "Calculate 8*7/2+5*4/2. Reply with only the number."
                payload.pop("max_tokens")
                payload["max_completion_tokens"] = 256
        return self._render(
            model_id,
            [{"role": "user", "content": content}],
            payload,
            probe_png=image,
            reasoning=capability == "reasoning",
        )

    def _usage(self, response):
        usage = response.get("usage")
        if not isinstance(usage, dict):
            return None, None, {}

        def count(container, key):
            value = container.get(key) if isinstance(container, dict) else None
            return value if type(value) is int and 0 <= value <= 2_000_000_000 else None

        if self.anthropic:
            input_tokens, output_tokens = (
                count(usage, "input_tokens"),
                count(usage, "output_tokens"),
            )
            details = {}
            for field in ("cache_read_input_tokens", "cache_creation_input_tokens"):
                if field in usage:
                    cached = count(usage, field)
                    if cached is not None:
                        details[field] = cached
                    if input_tokens is not None:
                        if cached is None or input_tokens + cached > 2_000_000_000:
                            input_tokens = None
                        else:
                            input_tokens += cached
            return input_tokens, output_tokens, details

        details = {
            "cached_input_tokens": count(usage.get("prompt_tokens_details"), "cached_tokens"),
            "reasoning_tokens": count(usage.get("completion_tokens_details"), "reasoning_tokens"),
        }
        return (
            count(usage, "prompt_tokens"),
            count(usage, "completion_tokens"),
            {key: value for key, value in details.items() if value is not None},
        )

    def _capability_verified(self, response, capability):
        try:
            if self.anthropic:
                blocks = response["content"]
                text = "".join(block["text"] for block in blocks if block["type"] == "text")
                if capability == "tools":
                    return any(
                        block.get("type") == "tool_use"
                        and block.get("name") == _TOOL_NAME
                        and block.get("input") == {"result": "verified"}
                        for block in blocks
                    )
                if capability == "reasoning":
                    return bool(text.strip()) and any(
                        block.get("type") == "thinking"
                        and isinstance(block.get("thinking"), str)
                        and bool(block["thinking"].strip())
                        for block in blocks
                    )
            else:
                message = response["choices"][0]["message"]
                text = message.get("content") or ""
                if capability == "tools":
                    return any(
                        call["function"]["name"] == _TOOL_NAME
                        and _decode_provider_json(call["function"]["arguments"])
                        == {"result": "verified"}
                        for call in message.get("tool_calls", [])
                    )
                if capability == "reasoning":
                    if self.request_profile == "completion_tokens_no_thinking" and (
                        not isinstance(text, str) or text.strip() != "38"
                    ):
                        return False
                    detail = response.get("usage", {}).get("completion_tokens_details", {})
                    count = detail.get("reasoning_tokens")
                    return bool(text.strip()) and (
                        (
                            isinstance(message.get("reasoning_content"), str)
                            and bool(message["reasoning_content"].strip())
                        )
                        or (type(count) is int and count > 0)
                    )
            expected = "red" if capability == "vision" else "ok"
            return text.strip().strip(".!").casefold() == expected
        except (IndexError, KeyError, TypeError, ValueError, AttributeError):
            return False
