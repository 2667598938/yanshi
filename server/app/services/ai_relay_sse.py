"""Bounded parser for the one OpenAI-compatible chat stream used by our relay."""

import json
from dataclasses import dataclass

_MAX_LINE = 256 * 1024
_MAX_WIRE = 8 * 1024 * 1024
_MAX_CONTENT = 2 * 1024 * 1024
_MAX_LINES = 65536


class RelaySSEError(ValueError):
    @property
    def code(self):
        return self.args[0]


@dataclass(frozen=True)
class RelaySSE:
    content: str
    prompt_tokens: int | None
    output_tokens: int | None
    served_model: str | None
    truncated: bool


def _invalid(*_args):
    raise RelaySSEError("upstream_protocol_error")


def _object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        _invalid()
    return result


def _count(value):
    return type(value) is int and 0 <= value <= 2_000_000_000


def read_relay_sse(lines, *, on_delta, expected_model):
    """Read one completion. Transport must bound its readline before calling us."""
    pieces, fields = [], []
    wire = content_bytes = event_bytes = 0
    finished = model = usage = None
    for number, raw in enumerate(lines, 1):
        if not isinstance(raw, bytes):
            _invalid()
        wire += len(raw)
        if number > _MAX_LINES or len(raw) > _MAX_LINE or wire > _MAX_WIRE:
            raise RelaySSEError("response_too_large")
        raw = raw.removesuffix(b"\n").removesuffix(b"\r")
        if b"\r" in raw or b"\n" in raw:
            _invalid()
        if raw:
            field, _, value = raw.partition(b":")
            if field == b"event" and value.strip() == b"error":
                raise RelaySSEError("upstream_stream_error")
            if field == b"data":
                event_bytes += len(value) + 1
                if event_bytes > _MAX_LINE:
                    raise RelaySSEError("response_too_large")
                fields.append(value.removeprefix(b" "))
            continue
        if not fields:
            continue
        data = b"\n".join(fields)
        fields.clear()
        event_bytes = 0
        if data == b"[DONE]":
            if finished is None:
                raise RelaySSEError("upstream_incomplete")
            if model is None:
                raise RelaySSEError("upstream_model_mismatch")
            content = "".join(pieces)
            if not content.strip():
                code = "upstream_output_limit" if finished == "length" else "upstream_incomplete"
                raise RelaySSEError(code)
            return RelaySSE(content, *(usage or (None, None)), model, finished == "length")
        try:
            chunk = json.loads(
                data.decode("utf-8"), object_pairs_hook=_object, parse_constant=_invalid
            )
        except (ValueError, RecursionError):
            raise RelaySSEError("upstream_protocol_error") from None
        if not isinstance(chunk, dict):
            _invalid()
        if "error" in chunk:
            raise RelaySSEError("upstream_stream_error")
        if "model" in chunk:
            if chunk["model"] != expected_model:
                raise RelaySSEError("upstream_model_mismatch")
            model = expected_model
        choices = chunk.get("choices")
        if not isinstance(choices, list) or len(choices) > 1:
            _invalid()
        if choices:
            if finished is not None:
                _invalid()
            choice = choices[0]
            if (
                not isinstance(choice, dict)
                or type(choice.get("index")) is not int
                or choice["index"] != 0
            ):
                _invalid()
            delta = choice.get("delta")
            if not isinstance(delta, dict) or delta.get("role", "assistant") != "assistant":
                _invalid()
            text = delta.get("content")
            if text is not None:
                if not isinstance(text, str):
                    _invalid()
                try:
                    content_bytes += len(text.encode("utf-8"))
                except UnicodeEncodeError:
                    raise RelaySSEError("upstream_protocol_error") from None
                if content_bytes > _MAX_CONTENT:
                    raise RelaySSEError("response_too_large")
                if text:
                    if model is None:
                        raise RelaySSEError("upstream_model_mismatch")
                    pieces.append(text)
                    on_delta(text)
            reason = choice.get("finish_reason")
            if reason is not None:
                if reason not in ("stop", "length"):
                    raise RelaySSEError("upstream_incomplete")
                finished = reason
        reported = chunk.get("usage")
        if reported is not None:
            if finished is None or usage is not None or not isinstance(reported, dict):
                _invalid()
            p, o = reported.get("prompt_tokens"), reported.get("completion_tokens")
            if not _count(p) or not _count(o):
                _invalid()
            if "total_tokens" in reported and (
                not _count(reported["total_tokens"]) or reported["total_tokens"] != p + o
            ):
                _invalid()
            usage = (p, o)
        elif not choices:
            _invalid()
    raise RelaySSEError("upstream_incomplete")
