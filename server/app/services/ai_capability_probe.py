"""Bounded provider capability probes. Evidence comes from synthetic, observed replies."""

import asyncio
import base64
import io
import json
import secrets
import wave

import httpx
from PIL import Image, ImageDraw, UnidentifiedImageError

from ..errors import ApiError
from . import ai

_COMMON = frozenset({"text", "vision", "streaming", "usage", "context_limit", "file"})
_OPENAI_CHAT = frozenset({"tools", "structured_output", "reasoning", "cache"})
_MAX_BODY = 256 * 1024
_MAX_MEDIA_BODY = 4 * 1024 * 1024
_MAX_OUTPUT_TOKENS = 512
_EVENTS = frozenset({"message_start", "content_block_delta", "message_delta", "message_stop"})


class ProbeError(Exception):
    """Internal fixed failure code."""


def supported_capabilities(provider_id):
    provider = ai.PROVIDERS.get(provider_id, {})
    if provider.get("protocol") == "anthropic":
        return _COMMON
    if provider.get("protocol") != "openai":
        return frozenset()
    extra = {"image", "audio"} if provider_id == "openai" else set()
    return _COMMON | _OPENAI_CHAT | extra


def check_capability(provider_id, capability, context_limit=None):
    if capability not in supported_capabilities(provider_id):
        raise ApiError(409, 40901, "该供应商适配器尚不支持这项能力实测")
    if capability == "context_limit" and (type(context_limit) is not int or not 1 <= context_limit <= 4096):
        raise ApiError(409, 40901, "声明的上下文长度超出本次合成实测上限")


def _result(status, reason=None, usage=None):
    prompt_tokens, completion_tokens = usage or (None, None)
    return {
        "status": status,
        "reason": reason,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
    }


def _tokens(value):
    return value if type(value) is int and 0 <= value <= 2**31 - 1 else None


def _usage(info, anthropic):
    if not isinstance(info, dict):
        return None, None
    names = ("input_tokens", "output_tokens") if anthropic else ("prompt_tokens", "completion_tokens")
    return tuple(_tokens(info.get(name)) for name in names)


def _colored_tiles():
    colors = ("red", "green", "blue", "yellow")
    labels = [secrets.choice(colors) for _ in range(6)]
    image = Image.new("RGB", (384, 96))
    drawing = ImageDraw.Draw(image)
    for i, color in enumerate(labels):
        drawing.rectangle((i * 64, 0, i * 64 + 63, 95), fill=color)
    return image, " ".join(labels)


def _file_content(anthropic, prompt):
    image, answer = _colored_tiles()
    buffer = io.BytesIO()
    image.save(buffer, format="PDF")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    if anthropic:
        parts = [
            {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": encoded}},
            {"type": "text", "text": prompt},
        ]
    else:
        parts = [
            {"type": "file", "file": {"filename": "synthetic-probe.pdf", "file_data": "data:application/pdf;base64," + encoded}},
            {"type": "text", "text": prompt},
        ]
    return parts, answer


def _challenge(capability, anthropic):
    answer = secrets.token_hex(6)
    prompt = f"Reply with exactly this code: {answer}"
    if capability in {"context_limit", "cache"}:
        # Moderately large synthetic prefix. Actual token counts come only from the response.
        # The quote for these capability plans has to cover this fixed input envelope.
        prefix = (" sky tree lake river cloud book lamp chair field snow noon stone" * 300)
        prompt = f"Beginning code: {answer}. Ignore the following sample:{prefix}\nReply only with the beginning code."
    if capability not in {"vision", "file"}:
        return prompt, answer
    prompt = "Give the colors of the six adjacent tiles left to right as lowercase color names separated by single spaces."
    if capability == "file":
        return _file_content(anthropic, prompt)
    image, answer = _colored_tiles()
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    source = base64.b64encode(buffer.getvalue()).decode("ascii")
    parts = [
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + source}},
        {"type": "text", "text": prompt},
    ]
    if anthropic:
        _, converted = ai.openai_to_anthropic_messages([{"role": "user", "content": parts}])
        parts = converted[0]["content"]
    return parts, answer


def _payload(provider, model, capability, prompt):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}]}
    token_limit = "max_completion_tokens" if provider == "openai" and capability != "audio" else "max_tokens"
    body[token_limit] = _MAX_OUTPUT_TOKENS
    if capability == "streaming":
        body["stream"] = True
    elif capability == "tools":
        schema = {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"],
                  "additionalProperties": False}
        body.update(
            tools=[{"type": "function", "function": {"name": "record_probe", "parameters": schema}}],
            tool_choice={"type": "function", "function": {"name": "record_probe"}},
        )
    elif capability == "structured_output":
        body["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "probe", "strict": True,
            "schema": {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"],
                       "additionalProperties": False},
        }}
    elif capability == "audio":
        body.update(modalities=["text", "audio"], audio={"voice": "alloy", "format": "wav"})
    return body


def _parse_json(data):
    def unique_object(items):
        result = dict(items)
        if len(result) != len(items):
            raise ProbeError("invalid_response")
        return result

    value = json.loads(data, object_pairs_hook=unique_object)
    if not isinstance(value, dict):
        raise ProbeError("invalid_response")
    return value


def _check_identity(data, model, version):
    if data.get("model") != model:
        raise ProbeError("upstream_identity_mismatch")
    if version:
        upstream = data.get("model_version", data.get("revision", data.get("version")))
        if type(upstream) not in (str, int) or str(upstream) != version:
            raise ProbeError("upstream_identity_mismatch")


async def _read(client, url, headers, body, *, media=False, streaming=False):
    request_headers = {**headers, "Accept-Encoding": "identity"}
    if streaming:
        request_headers["Accept"] = "text/event-stream"
    async with client.stream("POST", url, headers=request_headers, json=body, follow_redirects=False) as response:
        if response.status_code != 200:
            raise ProbeError("upstream_rejected")
        if response.headers.get("Content-Encoding", "identity").strip().lower() != "identity":
            raise ProbeError("invalid_response")
        if streaming and response.headers.get("Content-Type", "").split(";", 1)[0].strip() != "text/event-stream":
            raise ProbeError("incomplete_stream")
        limit = _MAX_MEDIA_BODY if media else _MAX_BODY
        result = bytearray()
        async for chunk in response.aiter_bytes(chunk_size=32768):
            if len(result) + len(chunk) > limit:
                raise ProbeError("invalid_response")
            result.extend(chunk)
        return result


def _stream_output(body, model, version, anthropic):
    parts = []
    reported = {}
    finished = identity_seen = False
    finish_reason = None
    for line in body.decode("utf-8").splitlines():
        if not line.startswith("data:"):
            continue
        value = line[5:].strip()
        if value == "[DONE]" and not anthropic:
            finished = True
            break
        item = _parse_json(value)
        if anthropic:
            event = item.get("type")
            if event not in _EVENTS:
                continue
            if event == "message_start":
                message = item["message"]
                _check_identity(message, model, version)
                identity_seen = True
                reported.update(message.get("usage") or {})
            elif event == "content_block_delta":
                delta = item.get("delta") or {}
                if delta.get("type") == "text_delta":
                    parts.append(delta.get("text", ""))
            elif event == "message_delta":
                finish_reason = (item.get("delta") or {}).get("stop_reason")
                reported.update(item.get("usage") or {})
            elif event == "message_stop":
                finished = True
                break
        else:
            if item.get("model"):
                _check_identity(item, model, version)
                identity_seen = True
            choices = item.get("choices") or []
            if choices:
                choice = choices[0]
                delta = (choice.get("delta") or {}).get("content")
                if delta is not None:
                    parts.append(delta)
                finish_reason = choice.get("finish_reason") or finish_reason
            reported.update(item.get("usage") or {})
    if not finished or not identity_seen or finish_reason not in ("stop", "end_turn", "stop_sequence"):
        raise ProbeError("incomplete_stream")
    return "".join(parts), _usage(reported, anthropic)


def _media_verified(capability, payload):
    if capability == "audio":
        encoded = payload["choices"][0]["message"]["audio"]["data"]
        data = base64.b64decode(encoded, validate=True)
        with wave.open(io.BytesIO(data), "rb") as audio:
            frames = audio.getnframes()
            return (frames > 0 and audio.getframerate() > 0
                    and len(audio.readframes(frames)) == frames * audio.getnchannels() * audio.getsampwidth())
    item = payload["data"][0]
    data = base64.b64decode(item["b64_json"], validate=True)
    with Image.open(io.BytesIO(data)) as image:
        if image.format != "PNG" or not (128 <= image.width <= 1024 and 128 <= image.height <= 1024):
            return False
        image.verify()
        return True


def _proof(capability, response, anthropic, answer, context_limit):
    reported = response.get("usage") or {}
    usage = _usage(reported, anthropic)
    if capability == "audio":
        return _result("verified", usage=usage) if _media_verified(capability, response) else _result(
            "failed", "response_mismatch", usage
        )
    if anthropic:
        content = ai._anthropic_text_from_response(response)
        finish = response.get("stop_reason")
    else:
        choice = response["choices"][0]
        message = choice["message"]
        content = message.get("content") or ""
        finish = choice.get("finish_reason")
    if capability == "tools":
        calls = message.get("tool_calls") or []
        matched = (finish == "tool_calls" and len(calls) == 1
                   and calls[0].get("type") == "function"
                   and calls[0]["function"].get("name") == "record_probe"
                   and _parse_json(calls[0]["function"]["arguments"]) == {"code": answer})
    else:
        matched = finish in ("stop", "end_turn", "stop_sequence")
        if capability == "structured_output":
            matched = matched and _parse_json(content) == {"code": answer}
        else:
            matched = matched and " ".join(content.split()).lower() == answer.lower()
    if not matched:
        return _result("failed", "response_mismatch", usage)
    if capability == "usage" and not all(value is not None and value > 0 for value in usage):
        return _result("inconclusive", "unreported_usage", usage)
    if capability == "context_limit" and (usage[0] is None or usage[0] < context_limit):
        return _result("inconclusive", "unreported_usage", usage)
    if capability == "reasoning":
        details = reported.get("completion_tokens_details") or {}
        if not _tokens(details.get("reasoning_tokens")):
            return _result("inconclusive", "unreported_usage", usage)
    if capability == "cache":
        details = reported.get("prompt_tokens_details") or {}
        if not _tokens(details.get("cached_tokens", reported.get("prompt_cache_hit_tokens"))):
            return _result("inconclusive", "unreported_usage", usage)
    return _result("verified", usage=usage)


async def verify(client, connection, model, version, capability, *, context_limit=None):
    check_capability(connection.provider_id, capability, context_limit)
    anthropic = ai.PROVIDERS[connection.provider_id]["protocol"] == "anthropic"
    url, headers = ai.chat_endpoint(connection.provider_id, connection.endpoint, connection.api_key)
    prompt, answer = _challenge(capability, anthropic)
    payload = _payload(connection.provider_id, model, capability, prompt)
    try:
        async with asyncio.timeout(25):
            if capability == "image":
                # Image API identifies the serving model via the exact dedicated request.
                # A distinct version needs an observed version and cannot be proved by this endpoint.
                url = connection.endpoint.rstrip("/") + "/images/generations"
                payload = {"model": model, "prompt": "A solid blue square.", "n": 1,
                           "size": "1024x1024", "quality": "low", "output_format": "png"}
                response = _parse_json(await _read(client, url, headers, payload, media=True))
                if version:
                    _check_identity(response, model, version)
                return _result("verified") if _media_verified(capability, response) else _result(
                    "failed", "response_mismatch"
                )
            if capability == "streaming":
                stream = await _read(client, url, headers, payload, streaming=True)
                content, usage = _stream_output(stream, model, version, anthropic)
                status = "verified" if content.strip() == answer else "failed"
                return _result(status, None if status == "verified" else "response_mismatch", usage)
            samples = []
            for attempt in range(2 if capability == "cache" else 1):
                response = _parse_json(await _read(client, url, headers, payload, media=capability == "audio"))
                _check_identity(response, model, version)
                proof = _proof(capability, response, anthropic, answer, context_limit)
                samples.append(proof)
                if proof["status"] != "inconclusive" or attempt == 1:
                    if len(samples) > 1:
                        for name in ("prompt_tokens", "completion_tokens"):
                            totals = [sample[name] for sample in samples]
                            proof[name] = sum(totals) if all(value is not None for value in totals) else None
                    return proof
            return proof
    except ProbeError as exc:
        return _result("failed", exc.args[0])
    except (httpx.TimeoutException, TimeoutError):
        return _result("inconclusive", "timeout")
    except httpx.HTTPError:
        return _result("inconclusive", "transport_error")
    except (KeyError, IndexError, TypeError, ValueError, OverflowError, AttributeError, RecursionError,
            wave.Error, EOFError, UnidentifiedImageError, Image.DecompressionBombError):
        return _result("failed", "invalid_response")
