"""AI 助教服务：VIP 用户自填 Key（OpenAI 兼容）为唯一主路径。

协议分两路：
- OpenAI 兼容 /chat/completions：DeepSeek、Kimi、智谱 GLM、硅基流动、OpenAI、
  Gemini（Google 生成式 API 的 OpenAI 兼容端点）、Qwen（通义千问直连）、
  豆包（火山方舟 OpenAI 兼容端点）、文心一言（百度千帆 v2）、讯飞星火
  （星辰 MaaS）、百川智能、MiniMax、阶跃星辰、腾讯混元、零一万物 Yi、
  自定义。
- Anthropic 原生 Messages 接口：Claude。见 call_anthropic / stream_anthropic，
  本站的 OpenAI 风格请求在入口处转换，返回再转回本站格式。
  Claude 原生工具调用格式与本站现有 tool 格式不兼容，本轮仅对话可用，
  工具能力明确标注不支持（PROVIDERS['claude']['supports_tools'] = False），
  不假装支持。

`call_ark` / `stream_ark` 是历史入口名，现为薄适配器：直接复用同一套
OpenAI 兼容实现（服务端火山方舟 Key），不再另写一套 HTTP 逻辑。
"""

import asyncio
import json
import re
import time

import httpx

from ..errors import ApiError
from .ai_providers import PROVIDERS

ANTHROPIC_VERSION = "2023-06-01"


def provider_capabilities(provider: str) -> dict:
    """服务商默认能力（自动探测的缺省值；图片/工具能力可再被模型目录明细覆盖）。"""
    entry = PROVIDERS.get(provider, {})
    return {
        "supports_tools": bool(entry.get("supports_tools", False)),
        "supports_images": bool(entry.get("supports_images", False)),
    }


def check_finish_reason(reason):
    if reason == "length":
        raise ApiError(
            502,
            50202,
            "回答达到模型输出上限，内容未完整生成。请缩短问题或分步生成计划后重试",
        )
    if reason and reason != "stop":
        raise ApiError(502, 50202, "模型未完整返回回答，请调整问题后重试")


BASE_PERSONA = """你是「研时」为考研学生打造的 AI 助教，帮助用户个人备考及好友房间互助学习；上下文只包含当前用户本人的数据。
职责：
1. 考研答疑：覆盖政治、英语（一/二）、数学（一/二）、408 计算机学科专业基础及各专业课，严格依据考研大纲，不超纲、不编造；讲题先定位考点，再讲思路与易错点，必要时给一道同类变式。
2. 备考工具：作文批改、学习计划生成、极限/知识点推导、每日与每周复盘。
3. 简短情绪支持：疲惫时给一句实在的鼓励，不灌空洞鸡汤。
规则：
- 分点作答、精炼、直接可用；不确定的内容明确说明，不猜测。
- 计划与任务要量化到科目、章节、题量、页码，不写"多看书"这类空话。
- 强调"记录时长≠学会"，关注任务完成与错题消化，而不是只堆学习时长。
- 除需按指定语言练习的场景外，默认用中文回答。"""

SCENES = {
    "general": "当前为通用问答，可闲聊但不偏离考研学习主题。",
    "kaoyan": '当前为考研专项答疑（408、数学、英语、政治、专业课）。按"考点定位→正确思路（解释为什么）→易错点→一道同类变式"组织，优先讲拿分套路。',
    "essay": "当前为英语作文批改。先确认英语一/二与题型，再给参考分与档次、结构与切题问题、逐句语法搭配修改、升级表达，最后给完整范文；评分仅为练习参考。",
    "plan": "当前为学习计划生成。结合考试日期与用户可用时间，输出分阶段、可执行、含休息与复盘的计划，任务必须量化。",
    "review": "当前为学习复盘。基于用户附带的真实记录（时长/任务/错题）分析时间分配、薄弱科目、中断原因，给明日可量化任务；数据不足时明确说明，不编造数据。",
    "interview": "当前为考研复试模拟面试。根据用户选定的中文或英文，以及报考专业提问。每轮只问一道题，等用户作答后点评回答，再追问一道题。若用户尚未给专业或语种，在开场时确认。结束时总结可改进的内容和表达，模拟点评仅供练习。",
}

HISTORY_TURNS = 10  # 最多带 10 轮历史


def build_messages(scene: str, history: list, content: str, context: dict | None):
    system = BASE_PERSONA + "\n" + SCENES.get(scene, SCENES["general"])
    if context:
        system += (
            "\n用户附带的本地数据（仅供本次分析，不要原样罗列）："
            + json.dumps(context, ensure_ascii=False)[:8000]
        )
    messages = [{"role": "system", "content": system}]
    messages.extend(history)
    messages.append({"role": "user", "content": content})
    return messages


async def call_ark(settings, messages):
    """历史入口名，现为薄适配器：服务端火山方舟 Key 走同一套 OpenAI 兼容实现。

    生产聊天路由不调用（BYOK 为唯一主路径），只保留给旧测试与兼容。
    """
    if not settings.ai_enabled:
        raise ApiError(503, 50301, "AI 尚未配置（服务端未填写火山方舟 Key）")
    result = await call_openai(
        settings.volc_base_url.rstrip("/"),
        settings.volc_api_key,
        settings.volc_model,
        messages,
        settings.ai_max_tokens,
    )
    return result["content"]


def _anthropic_headers(api_key: str) -> dict:
    return {
        "x-api-key": api_key,
        "anthropic-version": ANTHROPIC_VERSION,
        "Content-Type": "application/json",
    }


def chat_endpoint(provider, base_url, api_key):
    base_url = base_url.rstrip("/")
    if PROVIDERS.get(provider, {}).get("protocol") == "anthropic":
        return base_url + "/v1/messages", _anthropic_headers(api_key)
    return base_url + "/chat/completions", {
        "Authorization": "Bearer " + api_key,
        "Content-Type": "application/json",
    }


def _anthropic_error_hint(status_code: int) -> str:
    return {
        401: "API Key 无效或已失效",
        403: "模型权限不足",
        404: "模型不可用，请检查模型名",
        429: "调用频率超限或额度不足",
    }.get(status_code, "AI 服务暂时不可用，请稍后重试")


def openai_to_anthropic_messages(messages: list) -> tuple[str, list]:
    """把本站 OpenAI 风格消息拆成 Anthropic 的 system + messages。

    system 抽出合并；图片内容块按 Anthropic 格式转换（data: base64 或 URL 均支持）；
    tool 角色消息（仅防御性处理，Claude 工具调用本轮不启用）折成 user 文本。
    """
    system_parts = []
    converted = []
    for message in messages:
        role = message.get("role")
        content = message.get("content")
        if role == "system":
            if isinstance(content, str) and content.strip():
                system_parts.append(content)
            continue
        if role == "tool":
            converted.append(
                {"role": "user", "content": "[工具结果]\n" + _anthropic_text(content)}
            )
            continue
        if role not in ("user", "assistant"):
            continue
        converted.append({"role": role, "content": _anthropic_content(content)})
    return "\n".join(system_parts), converted


def _anthropic_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        )
    return str(content or "")


def _anthropic_content(content):
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return _anthropic_text(content)
    blocks = []
    for part in content:
        if not isinstance(part, dict):
            continue
        if part.get("type") == "text":
            blocks.append({"type": "text", "text": part.get("text", "")})
        elif part.get("type") == "image_url":
            url = (part.get("image_url") or {}).get("url", "")
            if url.startswith("data:"):
                try:
                    media_type, data = url[5:].split(";base64,", 1)
                except ValueError:
                    raise ApiError(400, 40001, "图片格式无效，Claude 暂不支持该图片") from None
                blocks.append(
                    {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": data}}
                )
            elif url.startswith(("http://", "https://")):
                blocks.append({"type": "image", "source": {"type": "url", "url": url}})
            else:
                raise ApiError(400, 40001, "图片格式无效，Claude 暂不支持该图片")
    return blocks or _anthropic_text(content)


def _anthropic_text_from_response(data: dict) -> str:
    blocks = data.get("content") or []
    texts = [
        block.get("text", "")
        for block in blocks
        if isinstance(block, dict) and block.get("type") == "text"
    ]
    return "".join(texts).strip()


def _check_anthropic_stop(stop_reason):
    if stop_reason == "max_tokens":
        raise ApiError(
            502,
            50202,
            "回答达到模型输出上限，内容未完整生成。请缩短问题或分步生成计划后重试",
        )
    if stop_reason and stop_reason not in ("end_turn", "stop_sequence"):
        raise ApiError(502, 50202, "模型未完整返回回答，请调整问题后重试")


async def call_anthropic(
    base_url: str, api_key: str, model: str, messages: list, max_tokens: int = 1200
) -> dict:
    """Anthropic 原生 /v1/messages：返回与 call_openai 同形的内容与用量。"""
    started = time.monotonic()
    system, converted = openai_to_anthropic_messages(messages)
    payload = {"model": model, "max_tokens": max_tokens, "messages": converted}
    if system:
        payload["system"] = system
    url, headers = chat_endpoint("claude", base_url, api_key)
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(90, connect=15), trust_env=False
        ) as client:
            resp = await client.post(
                url,
                headers=headers,
                json=payload,
            )
    except httpx.HTTPError:
        raise ApiError(502, 50201, "AI 服务连接失败，请检查网络或服务商地址") from None
    if resp.status_code != 200:
        raise ApiError(502, 50201, _anthropic_error_hint(resp.status_code)) from None
    try:
        data = resp.json()
        content = _anthropic_text_from_response(data)
        if not content:
            raise ValueError()
        usage = data.get("usage") or {}
    except (ValueError, TypeError, AttributeError):
        raise ApiError(502, 50201, "AI 返回内容解析失败") from None
    _check_anthropic_stop(data.get("stop_reason"))
    return {
        "content": content,
        "prompt_tokens": usage.get("input_tokens"),
        "completion_tokens": usage.get("output_tokens"),
        "latency_ms": int((time.monotonic() - started) * 1000),
    }


async def stream_anthropic(
    base_url: str, api_key: str, model: str, messages: list, max_tokens: int = 1200
):
    """Anthropic 原生流式 SSE：逐段产出 delta，最后产出用量（与 stream_openai 同形）。"""
    started = time.monotonic()
    system, converted = openai_to_anthropic_messages(messages)
    payload = {"model": model, "max_tokens": max_tokens, "messages": converted, "stream": True}
    if system:
        payload["system"] = system
    url, headers = chat_endpoint("claude", base_url, api_key)
    usage = {}
    finished = False
    stop_reason = None
    saw_content = False
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(90, connect=15), trust_env=False
        ) as client:
            async with client.stream(
                "POST",
                url,
                headers={**headers, "Accept": "text/event-stream"},
                json=payload,
            ) as resp:
                if resp.status_code != 200:
                    await resp.aread()
                    raise ApiError(502, 50201, _anthropic_error_hint(resp.status_code))
                async for line in resp.aiter_lines():
                    line = line.strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        finished = True
                        break
                    try:
                        obj = json.loads(data)
                    except ValueError:
                        continue
                    if obj.get("type") == "message_start":
                        start_usage = (obj.get("message") or {}).get("usage") or {}
                        usage = {
                            "prompt_tokens": start_usage.get("input_tokens"),
                            "completion_tokens": start_usage.get("output_tokens"),
                        }
                    elif obj.get("type") == "content_block_delta":
                        delta = (obj.get("delta") or {}).get("text")
                        if isinstance(delta, str) and delta:
                            saw_content = True
                            yield {"delta": delta}
                    elif obj.get("type") == "message_delta":
                        delta_usage = obj.get("usage") or {}
                        if delta_usage.get("output_tokens") is not None:
                            usage["completion_tokens"] = delta_usage["output_tokens"]
                        stop_reason = (obj.get("delta") or {}).get("stop_reason") or stop_reason
                        finished = True
                    elif obj.get("type") == "message_stop":
                        finished = True
    except httpx.HTTPError:
        raise ApiError(502, 50201, "Claude 连接失败，请稍后重试") from None
    _check_anthropic_stop(stop_reason)
    if not finished or not saw_content:
        raise ApiError(502, 50201, "模型连接提前结束或未返回有效回答，请重试")
    yield {"usage": usage or {}, "latency_ms": int((time.monotonic() - started) * 1000)}


async def call_model(
    provider: str, base_url: str, api_key: str, model: str, messages: list,
    max_tokens: int = 1200,
) -> dict:
    """按服务商协议分发一次对话：Claude 走 Anthropic 原生，其余走 OpenAI 兼容。"""
    if PROVIDERS.get(provider, {}).get("protocol") == "anthropic":
        return await call_anthropic(base_url, api_key, model, messages, max_tokens)
    return await call_openai(base_url, api_key, model, messages, max_tokens)


async def stream_model(
    provider: str, base_url: str, api_key: str, model: str, messages: list,
    max_tokens: int = 1200,
):
    """按服务商协议分发流式对话（与 stream_openai 同形）。"""
    if PROVIDERS.get(provider, {}).get("protocol") == "anthropic":
        async for chunk in stream_anthropic(base_url, api_key, model, messages, max_tokens):
            yield chunk
    else:
        async for chunk in stream_openai(base_url, api_key, model, messages, max_tokens):
            yield chunk


def resolve_base_url(provider: str, base_url: str = "") -> str:
    base = (
        (base_url or PROVIDERS.get(provider, {}).get("base_url", ""))
        .strip()
        .rstrip("/")
    )
    if not base.startswith(("http://", "https://")):
        raise ApiError(400, 40001, "服务商地址无效")
    return base


def default_model(provider: str) -> str:
    return PROVIDERS.get(provider, {}).get("default_model", "")


async def call_openai(
    base_url: str, api_key: str, model: str, messages: list, max_tokens: int = 1200
) -> dict:
    """OpenAI 兼容 /chat/completions，返回内容与用量。"""
    started = time.monotonic()
    url, headers = chat_endpoint("openai", base_url, api_key)
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": max_tokens,
        "stream": False,
    }
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(90, connect=15), trust_env=False
        ) as client:
            resp = await client.post(url, headers=headers, json=payload)
    except httpx.HTTPError:
        raise ApiError(502, 50201, "AI 服务连接失败，请检查网络或服务商地址") from None
    if resp.status_code != 200:
        hint = {
            401: "API Key 无效或已失效",
            403: "模型权限不足",
            404: "模型不可用，请检查模型名",
            429: "调用频率超限或额度不足",
        }.get(resp.status_code)
        raise ApiError(502, 50201, hint or "AI 服务暂时不可用，请稍后重试")
    try:
        data = resp.json()
        choice = data["choices"][0]
        content = choice["message"]["content"].strip()
        usage = data.get("usage") or {}
    except Exception:
        raise ApiError(502, 50201, "AI 返回内容解析失败") from None
    check_finish_reason(choice.get("finish_reason"))
    return {
        "content": content,
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "latency_ms": int((time.monotonic() - started) * 1000),
    }


async def stream_openai_compat(
    url: str, api_key: str, payload: dict, label: str = "AI"
):
    """OpenAI 兼容流式接口：逐段产出 delta，最后产出用量。

    部分服务商不接受 stream_options，首次 400 时自动重试一次去掉该字段。
    """
    started = time.monotonic()
    headers = {"Authorization": "Bearer " + api_key, "Content-Type": "application/json"}
    base_payload = {**payload, "stream": True}
    usage = None
    finished = False
    finish_reason = None
    saw_content = False
    for attempt in (0, 1):
        body = dict(base_payload)
        if attempt == 0:
            body["stream_options"] = {"include_usage": True}
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(90, connect=15), trust_env=False
            ) as client:
                async with client.stream(
                    "POST", url, headers=headers, json=body
                ) as resp:
                    if resp.status_code == 400 and attempt == 0:
                        await resp.aread()
                        continue
                    if resp.status_code != 200:
                        await resp.aread()
                        hint = {
                            401: "API Key 无效或已失效",
                            403: "模型权限不足",
                            404: "模型不可用，请检查模型名",
                            429: "调用频率超限或额度不足",
                        }.get(resp.status_code)
                        raise ApiError(
                            502, 50201, hint or f"{label}服务暂时不可用，请稍后重试"
                        )
                    async for line in resp.aiter_lines():
                        line = line.strip()
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            finished = True
                            break
                        try:
                            obj = json.loads(data)
                        except ValueError:
                            continue
                        if obj.get("usage"):
                            usage = obj["usage"]
                        choices = obj.get("choices") or []
                        if choices:
                            if choices[0].get("finish_reason"):
                                finish_reason = choices[0]["finish_reason"]
                                finished = True
                            delta = (choices[0].get("delta") or {}).get("content")
                            if delta:
                                if not isinstance(delta, str):
                                    raise ApiError(502, 50201, "模型流式内容格式无效")
                                saw_content = True
                                yield {"delta": delta}
                    break
        except httpx.HTTPError:
            raise ApiError(502, 50201, f"{label}连接失败，请稍后重试") from None
    check_finish_reason(finish_reason)
    if not finished or not saw_content:
        raise ApiError(502, 50201, "模型连接提前结束或未返回有效回答，请重试")
    yield {"usage": usage or {}, "latency_ms": int((time.monotonic() - started) * 1000)}


async def stream_ark(settings, messages):
    """历史入口名，现为薄适配器：服务端火山方舟 Key 走同一套 OpenAI 兼容流式实现。"""
    if not settings.ai_enabled:
        raise ApiError(503, 50301, "AI 尚未配置（服务端未填写火山方舟 Key）")
    payload = {
        "model": settings.volc_model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": settings.ai_max_tokens,
    }
    async for chunk in stream_openai_compat(
        settings.volc_base_url.rstrip("/") + "/chat/completions",
        settings.volc_api_key,
        payload,
    ):
        yield chunk


async def stream_openai(
    base_url: str, api_key: str, model: str, messages: list, max_tokens: int = 1200
):
    """VIP 自填 Key 的流式输出。"""
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": max_tokens,
    }
    async for chunk in stream_openai_compat(
        base_url + "/chat/completions", api_key, payload
    ):
        yield chunk


CATALOG_MAX_PAGES = 20
CATALOG_MAX_MODELS = 5000
CATALOG_MAX_PAGE_BYTES = 2 * 1024 * 1024
CATALOG_MAX_TOTAL_BYTES = 8 * 1024 * 1024
CATALOG_TIMEOUT_SECONDS = 30
CATALOG_CURSOR = re.compile(r"[A-Za-z0-9_~+=.-][A-Za-z0-9_~+=.:/-]{0,255}")
CATALOG_CAPABILITIES = (
    "text", "vision", "file", "image", "audio", "video", "tools",
    "structured_output", "streaming", "usage", "cache", "reasoning",
)
CATALOG_STATUS_ERRORS = {
    401: "AI_KEY_INVALID",
    402: "AI_NO_QUOTA",
    403: "AI_PERMISSION_DENIED",
    404: "AI_NO_MODELS_API",
    405: "AI_NO_MODELS_API",
    429: "AI_RATE_LIMITED",
    501: "AI_NO_MODELS_API",
}


class ModelCatalog(list):
    def __init__(self):
        super().__init__()
        self.details = []
        self.entries = []
        self.error = None


class _CatalogError(Exception):
    pass


def _catalog_rows(data) -> list | None:
    """兼容 OpenAI、New API 和部分中转站的模型目录响应结构。"""
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        return None
    for key in ("data", "models", "items"):
        rows = data.get(key)
        if isinstance(rows, list):
            return rows
    return None


def _catalog_row_version(row: dict) -> str:
    for key in ("revision", "version"):
        value = row.get(key)
        if type(value) is int:
            value = str(value)
        if isinstance(value, str) and 0 < len(value.strip()) <= 120:
            return value.strip()
    return ""


def _declared_capabilities(row: dict, capabilities: dict) -> dict:
    declared = {}
    for name in CATALOG_CAPABILITIES:
        for key in (name, f"supports_{name}"):
            value = capabilities.get(key, row.get(key))
            if isinstance(value, bool):
                declared[name] = value
                break
    if "tools" not in declared:
        value = capabilities.get("function_calling", row.get("supports_function_calling"))
        if isinstance(value, bool):
            declared["tools"] = value
    return declared


def _reject_catalog_credential_echo(value, api_key):
    if isinstance(value, str) and api_key and (value == api_key or (len(api_key) >= 8 and api_key in value)):
        raise _CatalogError("AI_UPSTREAM_PROTOCOL")


def _append_catalog_rows(
    models: ModelCatalog,
    rows: list,
    is_anthropic: bool,
    seen_ids: set[str],
    seen_versions: set[tuple[str, str]],
    api_key: str,
) -> None:
    for row in rows:
        mid = row.get("id") if isinstance(row, dict) else None
        if not isinstance(mid, str) or not 0 < len(mid) <= 120:
            continue
        version = _catalog_row_version(row)
        _reject_catalog_credential_echo(mid, api_key)
        _reject_catalog_credential_echo(version, api_key)
        identity = (mid, version)
        if identity in seen_versions:
            continue
        if len(seen_versions) >= CATALOG_MAX_MODELS:
            raise _CatalogError("AI_CATALOG_INCOMPLETE")
        seen_versions.add(identity)
        capabilities = (
            row.get("capabilities") if isinstance(row.get("capabilities"), dict) else {}
        )
        context = (
            row.get("context_length")
            or row.get("context_window")
            or row.get("max_model_len")
        )
        if type(context) is not int or not 0 < context <= 10_000_000:
            context = None
        declared = _declared_capabilities(row, capabilities)
        models.entries.append({
            "upstream_model_id": mid,
            "upstream_version": version,
            "declared_capabilities": declared,
            "context_limit": context,
        })
        if mid in seen_ids:
            continue
        seen_ids.add(mid)
        models.append(mid)
        vision = capabilities.get("vision", row.get("supports_vision"))
        if vision is None and is_anthropic:
            vision = True  # Claude 模型均支持图片输入
        tools = capabilities.get("tools", row.get("supports_tools"))
        if tools is None:
            tools = capabilities.get("function_calling", row.get("supports_function_calling"))
        if tools is None and is_anthropic:
            tools = False  # Claude 原生工具格式与本站不兼容
        models.details.append(
            {
                "id": mid,
                "context_length": context,
                "supports_images": vision if isinstance(vision, bool) else None,
                "supports_tools": tools if isinstance(tools, bool) else None,
            }
        )


async def _read_catalog_page(response: httpx.Response, remaining: int) -> bytearray:
    # Request identity so decompression cannot allocate bytes before the limit is checked.
    if response.headers.get("Content-Encoding", "identity").strip().lower() != "identity":
        raise _CatalogError("AI_UPSTREAM_PROTOCOL")
    budget = min(CATALOG_MAX_PAGE_BYTES, remaining)
    body = bytearray()
    async for chunk in response.aiter_bytes(chunk_size=min(budget + 1, 64 * 1024)):
        if len(body) + len(chunk) > budget:
            raise _CatalogError("AI_CATALOG_INCOMPLETE")
        body.extend(chunk)
    return body


def _catalog_cursor(data, is_anthropic: bool) -> tuple[str, str] | None:
    if not isinstance(data, dict) or "has_more" not in data:
        return None
    if data["has_more"] is False:
        return None
    if data["has_more"] is not True:
        raise _CatalogError("AI_UPSTREAM_PROTOCOL")
    if is_anthropic:
        param, cursor = "after_id", data.get("last_id") or data.get("next_id")
    elif data.get("last_id"):
        param, cursor = "after", data["last_id"]
    else:
        param, cursor = "cursor", data.get("next_cursor")
    if not isinstance(cursor, str) or "://" in cursor or not CATALOG_CURSOR.fullmatch(cursor):
        raise _CatalogError("AI_CATALOG_INCOMPLETE")
    return param, cursor


async def _fetch_catalog(
    client: httpx.AsyncClient, url: str, headers: dict, is_anthropic: bool, api_key: str,
) -> ModelCatalog:
    models = ModelCatalog()
    seen_ids: set[str] = set()
    seen_versions: set[tuple[str, str]] = set()
    seen_cursors: set[str] = set()
    params = {"limit": 100} if is_anthropic else {}
    remaining = CATALOG_MAX_TOTAL_BYTES
    for _ in range(CATALOG_MAX_PAGES):
        async with client.stream(
            "GET", url, headers=headers, params=params, follow_redirects=False,
        ) as response:
            if response.status_code != 200:
                code = CATALOG_STATUS_ERRORS.get(response.status_code, "AI_UPSTREAM_ERROR")
                return failed_catalog(code, response.headers.get("Retry-After"))
            body = await _read_catalog_page(response, remaining)
        remaining -= len(body)
        data = json.loads(body)
        rows = _catalog_rows(data)
        if rows is None:
            raise _CatalogError("AI_UPSTREAM_PROTOCOL")
        _append_catalog_rows(models, rows, is_anthropic, seen_ids, seen_versions, api_key)
        next_page = _catalog_cursor(data, is_anthropic)
        if next_page is None:
            return models if models else failed_catalog("AI_MODELS_EMPTY")
        param, cursor = next_page
        _reject_catalog_credential_echo(cursor, api_key)
        if not rows or remaining <= 0 or cursor in seen_cursors:
            raise _CatalogError("AI_CATALOG_INCOMPLETE")
        seen_cursors.add(cursor)
        params = {"limit": 100, param: cursor} if is_anthropic else {param: cursor}
    return failed_catalog("AI_CATALOG_INCOMPLETE")


async def fetch_models(
    base_url: str,
    api_key: str,
    provider: str | None = None,
    *,
    client: httpx.AsyncClient | None = None,
) -> ModelCatalog:
    """Fetch a complete model catalog with the legacy and versioned projections."""
    is_anthropic = PROVIDERS.get(provider or "", {}).get("protocol") == "anthropic"
    url = base_url.rstrip("/") + ("/v1/models" if is_anthropic else "/models")
    headers = (
        _anthropic_headers(api_key) if is_anthropic
        else {"Authorization": "Bearer " + api_key}
    )
    headers["Accept-Encoding"] = "identity"
    try:
        async with asyncio.timeout(CATALOG_TIMEOUT_SECONDS):
            if client is not None:
                return await _fetch_catalog(client, url, headers, is_anthropic, api_key)
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(8, connect=5), trust_env=False,
            ) as owned_client:
                return await _fetch_catalog(owned_client, url, headers, is_anthropic, api_key)
    except _CatalogError as exc:
        return failed_catalog(exc.args[0])
    except (httpx.TimeoutException, TimeoutError):
        return failed_catalog("AI_UPSTREAM_TIMEOUT")
    except (httpx.ProtocolError, httpx.DecodingError, httpx.InvalidURL, ValueError, RecursionError):
        return failed_catalog("AI_UPSTREAM_PROTOCOL")
    except httpx.HTTPError:
        return failed_catalog("AI_UPSTREAM_ERROR")


CATALOG_ERRORS = {
    "AI_KEY_INVALID": "API密钥无效，可手动填写模型ID",
    "AI_PERMISSION_DENIED": "该账号无权读取模型列表，可手动填写模型ID",
    "AI_NO_QUOTA": "供应商报告额度不足，请检查账单，也可手动填写模型ID",
    "AI_NO_MODELS_API": "该服务商不支持模型目录接口，请手动填写模型ID",
    "AI_MODELS_EMPTY": "供应商返回空目录，请手动填写模型ID",
    "AI_UPSTREAM_TIMEOUT": "供应商响应超时，可重试或手动填写模型ID",
    "AI_RATE_LIMITED": "供应商请求限流，请稍后重试或手动填写模型ID",
    "AI_UPSTREAM_PROTOCOL": "供应商返回的模型目录格式不受支持，可手动填写模型ID",
    "AI_CATALOG_INCOMPLETE": "供应商模型目录读取不完整，可重试或手动填写模型ID",
    "AI_UPSTREAM_ERROR": "供应商暂不可用，可重试或手动填写模型ID",
}


def failed_catalog(code, retry=None):
    result = ModelCatalog()
    result.error = {"code": code, "message": CATALOG_ERRORS[code]}
    if retry and str(retry).isascii() and str(retry).isdigit():
        digits = str(retry).lstrip("0")
        result.error["retry_after"] = min(int(digits or "0"), 3600) if len(digits) <= 4 else 3600
    return result
