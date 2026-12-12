"""Strict framing for upstream SSE. An invalid event invalidates the run."""

import codecs
import hashlib
import json
import re

from ..errors import ApiError

ACTIVE = {"waiting_first_token", "streaming"}
MAX_EVENT = 1024 * 1024
LINE_END = re.compile(r"\r\n|[\r\n]")


def assistant_message_state(trace):
    if state := trace.get("state"):
        return state
    # Older conversations recorded completion through flags or an empty trace.
    if trace.get("aborted"):
        return "canceled"
    if trace.get("interrupted") or trace.get("truncated"):
        return "interrupted"
    if trace.get("failed"):
        return "failed"
    return "succeeded"


class StreamInterrupted(ApiError):
    def __init__(self, message="模型连接提前结束，请重试"):
        super().__init__(502, 50201, message)
        self.args = (message,)


class OutputTruncated(ApiError):
    def __init__(self, content=""):
        super().__init__(
            502, 50202, "回答达到模型输出上限，内容未完整生成。请缩短问题或分步生成计划后重试"
        )
        self.content = content
        self.args = (self.message,)


NEWAPI_REFERENCE_HEADERS = ("x-oneapi-request-id",)
PROVIDER_REFERENCE_HEADERS = (
    "request-id", "x-request-id", "x-eop-request-id", "trace-id", *NEWAPI_REFERENCE_HEADERS,
)


def response_request_id(headers, api_key, *, names=PROVIDER_REFERENCE_HEADERS):
    for name in names:
        value = headers.get(name)
        if value and api_key not in value and re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value):
            return value
    return None


def token_observation(usage, request_id=None, latency_ms=None):
    usage = usage if isinstance(usage, dict) else {}
    value = {key: usage.get(key) for key in ("prompt_tokens", "completion_tokens")}
    return {
        **{
            key: count if type(count) is int and count >= 0 else None
            for key, count in value.items()
        },
        "provider_request_id": request_id,
        "latency_ms": latency_ms,
    }


async def sse_data(chunks):
    decoder = codecs.getincrementaldecoder("utf-8-sig")(errors="strict")
    buffer, fields, event_id, previous_id = "", [], None, None
    size = 0
    seen = {}

    def feed(text, final=False):
        nonlocal buffer
        buffer += text
        # Retain a trailing CR until we know whether an LF follows in the next chunk.
        end = len(buffer) - int(not final and buffer.endswith("\r"))
        offset = 0
        for ending in LINE_END.finditer(buffer, 0, end):
            line = buffer[offset : ending.start()]
            offset = ending.end()
            yield from field(line)
        buffer = buffer[offset:]
        if len(buffer) + size > MAX_EVENT:
            raise StreamInterrupted("模型流式事件过大")
        if final:
            if buffer:
                yield from field(buffer)
            yield from field("")

    def field(line):
        nonlocal fields, event_id, previous_id, size
        if not line:
            data, identity = "\n".join(fields), event_id
            fields, event_id, size = [], None, 0
            if data:
                if identity is not None:
                    digest = hashlib.sha256(data.encode()).digest()
                    if identity in seen:
                        if seen[identity] != digest:
                            raise StreamInterrupted("模型流式事件标识重复，内容不一致")
                        return
                    if len(seen) >= 65536:
                        raise StreamInterrupted("模型流式事件过多")
                    if identity.isascii() and identity.isdecimal():
                        number = identity.lstrip("0")
                        order = (len(number), number)
                        if previous_id is not None and order <= previous_id:
                            raise StreamInterrupted("模型流式事件顺序无效")
                        previous_id = order
                    seen[identity] = digest
                yield data
            return
        size += len(line)
        if size > MAX_EVENT:
            raise StreamInterrupted("模型流式事件过大")
        name, _, value = line.partition(":")
        value = value.removeprefix(" ")
        if name == "data":
            fields.append(value)
        elif name == "id" and value and "\x00" not in value:
            event_id = value

    try:
        async for chunk in chunks:
            for data in feed(decoder.decode(chunk)):
                yield data
        for data in feed(decoder.decode(b"", final=True), final=True):
            yield data
    except UnicodeError:
        raise StreamInterrupted("模型流式响应的 UTF-8 编码无效") from None


def decode_event(data):
    try:
        obj = json.loads(data)
        if not isinstance(obj, dict):
            raise ValueError()
        return obj
    except ValueError:
        raise StreamInterrupted("模型流式响应包含无效 JSON") from None


def encode_event(run_id, sequence, payload):
    event = {"run_id": run_id, "sequence": sequence, **payload}
    return f"id: {run_id}:{sequence}\ndata: " + json.dumps(event, ensure_ascii=False) + "\n\n"
