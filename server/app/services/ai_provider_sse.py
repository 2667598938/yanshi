"""Bounded parsing of provider text streams; no tools or hidden reasoning are delivered."""

import contextlib
import socket
import threading

from .ai_providers import _MAX_RESPONSE, ProviderError, _decode_provider_json, _is_error_envelope

MAX_FRAMES = 32_768


class StreamAbort:
    """Allow the request owner to interrupt an in-flight read without sharing HTTP state."""

    def __init__(self):
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._socket = None

    def check(self):
        if self._event.is_set():
            raise ProviderError("upstream_interrupted")

    def bind(self, sock):
        with self._lock:
            self._socket = sock
            self.check()

    def cancel(self):
        self._event.set()
        with self._lock:
            if self._socket is not None:
                with contextlib.suppress(OSError):
                    self._socket.shutdown(socket.SHUT_RDWR)

    def unbind(self):
        with self._lock:
            self._socket = None


def frames(response, abort):
    """Decode complete SSE events, never raw network chunks (UTF-8 may straddle reads)."""
    total, count = 0, 0
    data = []
    while True:
        abort.check()
        line = response.readline(_MAX_RESPONSE + 1 - total)
        abort.check()
        total += len(line)
        if total > _MAX_RESPONSE:
            raise ProviderError("response_too_large")
        if not line:
            break
        if total == _MAX_RESPONSE:
            raise ProviderError("response_too_large")
        if not line.endswith(b"\n"):
            raise ProviderError("upstream_incomplete")
        line = line.rstrip(b"\r\n")
        if not line:
            if data:
                count += 1
                if count > MAX_FRAMES:
                    raise ProviderError("response_too_large")
                yield b"\n".join(data).decode("utf-8", errors="strict")
                data.clear()
        elif line.startswith(b"data:"):
            value = line[5:]
            data.append(value[1:] if value.startswith(b" ") else value)
    if data:
        raise ProviderError("upstream_incomplete")


class TextBuffer:
    def __init__(self, secret, on_delta):
        self.secret = secret
        self.on_delta = on_delta
        self.parts = []
        self.pending = ""
        self.size = 0

    def add(self, text):
        if not isinstance(text, str):
            raise ProviderError("upstream_protocol_error")
        self.size += len(text.encode("utf-8", errors="strict"))
        if self.size > _MAX_RESPONSE:
            raise ProviderError("response_too_large")
        self.parts.append(text)
        pending = self.pending + text
        if self.secret and self.secret in pending:
            raise ProviderError("upstream_protocol_error")
        # Hold only a possible prefix of the confidential key, across chunks.
        # Never emit a split credential in provisional response text.
        hold = 0
        for length in range(1, min(len(self.secret) - 1, len(pending)) + 1):
            if pending.endswith(self.secret[:length]):
                hold = length
        self.pending = pending[-hold:] if hold else ""
        visible = pending[:-hold] if hold else pending
        if visible and self.on_delta:
            self.on_delta(visible)

    def finish(self, reason):
        content = "".join(self.parts)
        if reason in {"length", "max_tokens"} and not content.strip():
            raise ProviderError("upstream_output_limit")
        if not content.strip():
            raise ProviderError("upstream_protocol_error")
        if self.pending and self.on_delta:
            self.on_delta(self.pending)
        return content


def _dict(value):
    if not isinstance(value, dict):
        raise ProviderError("upstream_protocol_error")
    return value


def _payload(raw):
    obj = _dict(_decode_provider_json(raw))
    if _is_error_envelope(obj):
        raise ProviderError("upstream_incomplete")
    return obj


def openai_text(events, provider, model, on_delta):
    content = TextBuffer(provider.key, on_delta)
    reason, usage, served = None, None, None
    ended = False
    for raw in events:
        if raw == "[DONE]":
            ended = True
            break
        obj = _payload(raw)
        if "model" in obj:
            candidate = provider._served_model(model, obj)
            if candidate and served is not None and candidate != served:
                raise ProviderError("upstream_protocol_error")
            served = candidate or served
        choices = obj.get("choices")
        if not isinstance(choices, list) or len(choices) > 1:
            raise ProviderError("upstream_protocol_error")
        reported_usage = obj.get("usage")
        if not choices:
            if reported_usage is not None:
                if reason is None or usage is not None:
                    raise ProviderError("upstream_protocol_error")
                usage = _dict(reported_usage)
            continue
        if reason is not None:
            raise ProviderError("upstream_protocol_error")
        choice = _dict(choices[0])
        if choice.get("index", 0) != 0:
            raise ProviderError("upstream_protocol_error")
        delta = _dict(choice.get("delta", {}))
        if delta.get("tool_calls") or delta.get("function_call"):
            raise ProviderError("upstream_protocol_error")
        if delta.get("content") is not None:
            content.add(delta["content"])
        if choice.get("finish_reason") is not None:
            reason = choice["finish_reason"]
            if reason not in {"stop", "length"}:
                raise ProviderError("upstream_incomplete")
        # Some compatible gateways attach the final usage to the terminal
        # choice itself instead of emitting a separate empty choices frame.
        # Never accept mid-generation or conflicting usage.
        if reported_usage is not None:
            if reason is None or usage is not None:
                raise ProviderError("upstream_protocol_error")
            usage = _dict(reported_usage)
    if not ended or reason is None:
        raise ProviderError("upstream_incomplete")
    inputs, outputs, details = provider._settlement_usage({"usage": usage})
    return content.finish(reason), inputs, outputs, reason == "length", served, details


def _cumulative_usage(initial, final):
    """Messages reports running totals, not increments. Keep omitted initial fields."""
    for name in (
        "input_tokens",
        "output_tokens",
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
    ):
        if name in initial and name in final:
            before, after = initial[name], final[name]
            if type(before) is not int or type(after) is not int or not 0 <= before <= after:
                # Never let a later frame erase contradictory evidence and
                # turn a provisional reply into a settled one.
                return {}
    return {**initial, **final}


def anthropic_text(events, provider, model, on_delta):
    content = TextBuffer(provider.key, on_delta)
    started, ended = False, False
    usage, reason, served = {}, None, None
    blocks = {}
    next_block = 0
    for raw in events:
        obj = _payload(raw)
        kind = obj.get("type")
        if kind == "ping":
            continue
        if kind == "message_start":
            if started:
                raise ProviderError("upstream_protocol_error")
            started = True
            message = _dict(obj.get("message"))
            usage = dict(_dict(message.get("usage")))
            served = provider._served_model(model, message)
            continue
        if not started or (reason is not None and kind != "message_stop"):
            raise ProviderError("upstream_protocol_error")
        if kind == "content_block_start":
            index, block = obj.get("index"), _dict(obj.get("content_block"))
            if type(index) is not int or index != next_block or blocks:
                raise ProviderError("upstream_protocol_error")
            block_type = block.get("type")
            if block_type not in {"text", "thinking", "redacted_thinking"}:
                raise ProviderError("upstream_protocol_error")
            blocks[index] = block_type
            next_block += 1
            if block_type == "text":
                content.add(block.get("text", ""))
        elif kind == "content_block_delta":
            delta = _dict(obj.get("delta"))
            block_type = blocks.get(obj.get("index"))
            if block_type == "text" and delta.get("type") == "text_delta":
                content.add(delta.get("text"))
            elif block_type not in {"thinking", "redacted_thinking"}:
                raise ProviderError("upstream_protocol_error")
        elif kind == "content_block_stop":
            if obj.get("index") not in blocks:
                raise ProviderError("upstream_protocol_error")
            del blocks[obj["index"]]
        elif kind == "message_delta":
            if blocks:
                raise ProviderError("upstream_protocol_error")
            reason = _dict(obj.get("delta")).get("stop_reason")
            if reason not in {"end_turn", "stop_sequence", "max_tokens"}:
                raise ProviderError("upstream_incomplete")
            # Anthropic reports cumulative output, including the initial message.
            final_usage = _dict(obj.get("usage"))
            if "output_tokens" not in final_usage:
                raise ProviderError("upstream_protocol_error")
            usage = _cumulative_usage(usage, final_usage)
        elif kind == "message_stop":
            ended = True
            break
        # Unknown event types are ignored for forward compatibility; only the
        # explicit text events above are ever delivered.
    if not ended or not started or reason is None or blocks:
        raise ProviderError("upstream_incomplete")
    inputs, outputs, details = provider._usage({"usage": usage})
    return content.finish(reason), inputs, outputs, reason == "max_tokens", served, details
