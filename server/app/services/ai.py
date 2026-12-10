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

import json
import time
from contextlib import aclosing

import httpx

from ..errors import ApiError
from .ai_stream import (
    OutputTruncated,
    StreamInterrupted,
    decode_event,
    response_request_id,
    sse_data,
    token_observation,
)

ANTHROPIC_VERSION = "2023-06-01"

PROVIDERS = {
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-chat",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    "moonshot": {
        "label": "Kimi",
        "base_url": "https://api.moonshot.cn/v1",
        "default_model": "moonshot-v1-8k",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    "zhipu": {
        "label": "智谱 GLM",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "default_model": "glm-4-flash",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": True,
    },
    "siliconflow": {
        "label": "硅基流动",
        "base_url": "https://api.siliconflow.cn/v1",
        "default_model": "Qwen/Qwen2.5-7B-Instruct",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    "openai": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": True,
    },
    "claude": {
        "label": "Claude",
        "base_url": "https://api.anthropic.com",
        "default_model": "claude-sonnet-4-5",
        "protocol": "anthropic",
        "supports_tools": False,
        "supports_images": True,
    },
    "gemini": {
        "label": "Gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "default_model": "gemini-2.5-flash",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": True,
    },
    "qwen": {
        "label": "通义千问 Qwen",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "default_model": "qwen-plus",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": True,
    },
    "doubao": {
        "label": "豆包（火山方舟）",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "default_model": "",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": True,
    },
    # --- 2026-12-01 扩展：以下条目均以官方文档核实为准（见回报） ---
    # 文心一言（百度千帆）：OpenAI 兼容 v2 端点 + Bearer API Key（bce-v3/ALTAK-…）。
    # 旧版 v1 OAuth access_token 已被官方废弃，不再支持。默认模型 ernie-5.1 为
    # 当前旗舰（文本输入/输出，支持工具调用，不支持图片输入）。
    "qianfan": {
        "label": "文心一言（千帆）",
        "base_url": "https://qianfan.baidubce.com/v2",
        "default_model": "ernie-5.1",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    # 讯飞星火（星辰 MaaS）：新一代接入走 MaaS  host + Bearer MaaS API Key，
    # 模型 spark-x2.6（293B MoE 旗舰）。旧端点 spark-api-open.xf-yun.com/v1 只
    # 对应 4.0Ultra 等老模型，不再作为默认。
    "spark": {
        "label": "讯飞星火（星辰 MaaS）",
        "base_url": "https://maas-api.cn-huabei-1.xf-yun.com/v2",
        "default_model": "spark-x2.6",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    # 百川智能：OpenAI 兼容，Bearer 鉴权；Baichuan4-Turbo 为官方示例默认模型，
    # 支持 Function Calling（OpenAI tools 格式）。
    "baichuan": {
        "label": "百川智能",
        "base_url": "https://api.baichuan-ai.com/v1",
        "default_model": "Baichuan4-Turbo",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    # MiniMax：大陆账号默认 api.minimaxi.com/v1（国际账号为 api.minimax.io/v1，
    # 用户可在 AI 设置里手动改 base_url）。默认模型 MiniMax-M3.1-Flash 为官方
    # 文档当前推荐的 OpenAI 兼容模型 ID；M2 系列已于 2026-11 退役。
    "minimax": {
        "label": "MiniMax",
        "base_url": "https://api.minimaxi.com/v1",
        "default_model": "MiniMax-M3.1-Flash",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": True,
    },
    # 阶跃星辰：OpenAI 兼容，Bearer API Key；step-5-preview 为官方推荐旗舰
    # （1M 上下文，文本/图片/视频输入，面向多步骤 Agent 任务）。
    "stepfun": {
        "label": "阶跃星辰",
        "base_url": "https://api.stepfun.com/v1",
        "default_model": "step-5-preview",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": True,
    },
    # 腾讯混元：OpenAI 兼容，Bearer TokenHub API Key（不是 CAM SecretId/SK）。
    # hunyuan-turbos-latest 为腾讯云官方文档示例模型；混元正迁移至 TokenHub，
    # 新旗舰 Hy4（模型 ID hy4）用户可在模型栏手动填写。
    "hunyuan": {
        "label": "腾讯混元",
        "base_url": "https://api.hunyuan.cloud.tencent.com/v1",
        "default_model": "hunyuan-turbos-latest",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    # 零一万物 Yi：OpenAI 兼容，Bearer API Key；yi-lightning 为高性价比旗舰，
    # 支持 Function Calling。注：官方文档页未直接拉取，base_url 与模型 ID 由
    # 两家独立来源一致证实（见回报），使用中如遇 404 请先核对模型名。
    "yi": {
        "label": "零一万物 Yi",
        "base_url": "https://api.lingyiwanwu.com/v1",
        "default_model": "yi-lightning",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    "custom": {
        "label": "自定义",
        "base_url": "",
        "default_model": "",
        "protocol": "openai",
        # 自定义端点不预判模型能力，默认放开；实际是否支持由上游模型决定，
        # 用户可在设置页手动关闭不支持的图片/工具能力。
        "supports_tools": True,
        "supports_images": True,
    },
}


def provider_capabilities(provider: str) -> dict:
    """服务商默认能力（自动探测的缺省值；图片/工具能力可再被模型目录明细覆盖）。"""
    entry = PROVIDERS.get(provider, {})
    return {
        "supports_tools": bool(entry.get("supports_tools", False)),
        "supports_images": bool(entry.get("supports_images", False)),
    }


def check_finish_reason(reason):
    if reason == "length":
        raise OutputTruncated()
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


def _anthropic_endpoint(base_url):
    base = base_url.rstrip("/")
    return base + ("/messages" if base.endswith("/v1") else "/v1/messages")


def _uses_anthropic(provider):
    return provider == "anthropic" or PROVIDERS.get(provider, {}).get("protocol") == "anthropic"


def _anthropic_headers(api_key: str) -> dict:
    return {
        "x-api-key": api_key,
        "anthropic-version": ANTHROPIC_VERSION,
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
            converted.append({"role": "user", "content": "[工具结果]\n" + _anthropic_text(content)})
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
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": media_type, "data": data},
                    }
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
        raise OutputTruncated()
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
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(90, connect=15), trust_env=False
        ) as client:
            resp = await client.post(
                _anthropic_endpoint(base_url),
                headers=_anthropic_headers(api_key),
                json=payload,
            )
    except httpx.HTTPError:
        raise ApiError(502, 50201, "AI 服务连接失败，请检查网络或服务商地址") from None
    if resp.status_code != 200:
        raise ApiError(502, 50201, _anthropic_error_hint(resp.status_code)) from None
    try:
        data = resp.json()
        content = _anthropic_text_from_response(data)
        usage = data.get("usage") or {}
        observation = token_observation(
            {
                "prompt_tokens": usage.get("input_tokens"),
                "completion_tokens": usage.get("output_tokens"),
            },
            response_request_id(resp.headers, api_key),
            int((time.monotonic() - started) * 1000),
        )
    except (ValueError, TypeError, AttributeError):
        raise ApiError(502, 50201, "AI 返回内容解析失败") from None
    try:
        _check_anthropic_stop(data.get("stop_reason"))
        if not content:
            raise ApiError(502, 50201, "模型未返回有效回答，请重试")
    except ApiError as error:
        if isinstance(error, OutputTruncated):
            error.content = content
        error.observation = observation
        raise
    return {"content": content, **observation}


async def stream_anthropic(
    base_url: str, api_key: str, model: str, messages: list, max_tokens: int = 1200
):
    """Anthropic 原生流式 SSE：逐段产出 delta，最后产出用量（与 stream_openai 同形）。"""
    started = time.monotonic()
    system, converted = openai_to_anthropic_messages(messages)
    payload = {"model": model, "max_tokens": max_tokens, "messages": converted, "stream": True}
    if system:
        payload["system"] = system
    usage = {}
    finished = False
    stop_reason = None
    saw_content = False
    request_id = None
    try:
        async with (
            httpx.AsyncClient(timeout=httpx.Timeout(90, connect=15), trust_env=False) as client,
            client.stream(
                "POST",
                _anthropic_endpoint(base_url),
                headers={**_anthropic_headers(api_key), "Accept": "text/event-stream"},
                json=payload,
            ) as resp,
        ):
            request_id = response_request_id(resp.headers, api_key)
            if resp.status_code != 200:
                await resp.aread()
                raise ApiError(502, 50201, _anthropic_error_hint(resp.status_code))
            async for data in sse_data(resp.aiter_bytes()):
                if finished:
                    raise StreamInterrupted("Claude 在结束标记后继续输出")
                obj = decode_event(data)
                if obj.get("type") == "error":
                    raise ApiError(502, 50201, "Claude 返回流式错误，请检查模型权限和额度")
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
                elif obj.get("type") == "message_stop":
                    finished = True
    except ApiError as error:
        error.observation = token_observation(
            usage, request_id, int((time.monotonic() - started) * 1000)
        )
        raise
    except httpx.HTTPError:
        error = StreamInterrupted("Claude 连接失败，请稍后重试")
        error.observation = token_observation(
            usage, request_id, int((time.monotonic() - started) * 1000)
        )
        raise error from None
    observation = token_observation(usage, request_id, int((time.monotonic() - started) * 1000))
    try:
        if not finished:
            raise StreamInterrupted()
        _check_anthropic_stop(stop_reason)
        if not saw_content:
            raise ApiError(502, 50201, "模型未返回有效回答，请重试")
    except ApiError as error:
        error.observation = observation
        raise
    yield {"usage": usage or {}, **observation}


async def call_model(
    provider: str,
    base_url: str,
    api_key: str,
    model: str,
    messages: list,
    max_tokens: int = 1200,
) -> dict:
    """按服务商协议分发一次对话：Claude 走 Anthropic 原生，其余走 OpenAI 兼容。"""
    if _uses_anthropic(provider):
        return await call_anthropic(base_url, api_key, model, messages, max_tokens)
    return await call_openai(base_url, api_key, model, messages, max_tokens)


async def stream_model(
    provider: str,
    base_url: str,
    api_key: str,
    model: str,
    messages: list,
    max_tokens: int = 1200,
):
    """按服务商协议分发流式对话（与 stream_openai 同形）。"""
    stream = stream_anthropic if _uses_anthropic(provider) else stream_openai
    async with aclosing(stream(base_url, api_key, model, messages, max_tokens)) as response:
        async for chunk in response:
            yield chunk


def resolve_base_url(provider: str, base_url: str = "") -> str:
    base = (base_url or PROVIDERS.get(provider, {}).get("base_url", "")).strip().rstrip("/")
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
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": max_tokens,
        "stream": False,
    }
    headers = {"Authorization": "Bearer " + api_key, "Content-Type": "application/json"}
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
        content = choice["message"].get("content")
        content = content.strip() if isinstance(content, str) else ""
        usage = data.get("usage")
    except (ValueError, AttributeError, IndexError, KeyError, TypeError):
        raise ApiError(502, 50201, "AI 返回内容解析失败") from None
    observation = token_observation(
        usage,
        response_request_id(resp.headers, api_key),
        int((time.monotonic() - started) * 1000),
    )
    try:
        check_finish_reason(choice.get("finish_reason"))
        if not content:
            raise ApiError(502, 50201, "模型未返回有效回答，请重试")
    except ApiError as error:
        if isinstance(error, OutputTruncated):
            error.content = content
        error.observation = observation
        raise
    return {"content": content, **observation}


async def stream_openai_compat(url: str, api_key: str, payload: dict, label: str = "AI"):
    """OpenAI 兼容流式接口：逐段产出 delta，最后产出用量。

    仅当服务商明确拒绝 stream_options 时，使用同一模型重试一次。
    """
    started = time.monotonic()
    headers = {"Authorization": "Bearer " + api_key, "Content-Type": "application/json"}
    base_payload = {**payload, "stream": True}
    usage = None
    done_marker = False
    finish_reason = None
    saw_content = False
    request_id = None
    for attempt in (0, 1):
        body = dict(base_payload)
        if attempt == 0:
            body["stream_options"] = {"include_usage": True}
        try:
            async with (
                httpx.AsyncClient(timeout=httpx.Timeout(90, connect=15), trust_env=False) as client,
                client.stream("POST", url, headers=headers, json=body) as resp,
            ):
                request_id = response_request_id(resp.headers, api_key)
                if resp.status_code == 400 and attempt == 0:
                    detail = bytearray()
                    async for piece in resp.aiter_bytes(chunk_size=4096):
                        detail.extend(piece)
                        if len(detail) >= 16384:
                            break
                    try:
                        upstream = json.loads(detail).get("error") or {}
                    except (ValueError, AttributeError):
                        upstream = {}
                    if isinstance(upstream, dict) and upstream.get("param") == "stream_options":
                        continue
                if resp.status_code != 200:
                    hint = {
                        401: "API Key 无效或已失效",
                        403: "模型权限不足",
                        404: "模型不可用，请检查模型名",
                        429: "调用频率超限或额度不足",
                    }.get(resp.status_code)
                    raise ApiError(502, 50201, hint or f"{label}服务暂时不可用，请稍后重试")
                async for data in sse_data(resp.aiter_bytes()):
                    if done_marker:
                        raise StreamInterrupted("模型在结束标记后继续输出")
                    if data.strip() == "[DONE]":
                        done_marker = True
                        continue
                    obj = decode_event(data)
                    if obj.get("error"):
                        raise ApiError(502, 50201, "模型返回流式错误，请检查模型权限和额度")
                    if obj.get("usage"):
                        usage = obj["usage"]
                    choices = obj.get("choices") or []
                    if choices:
                        if not isinstance(choices, list) or not isinstance(choices[0], dict):
                            raise StreamInterrupted("模型流式内容格式无效")
                        choice = choices[0]
                        delta_frame = choice.get("delta") or {}
                        if not isinstance(delta_frame, dict):
                            raise StreamInterrupted("模型流式内容格式无效")
                        delta = delta_frame.get("content")
                        if finish_reason and (delta or choice.get("finish_reason")):
                            raise StreamInterrupted("模型在结束标记后继续输出")
                        if choice.get("finish_reason"):
                            finish_reason = choice["finish_reason"]
                        if delta:
                            if not isinstance(delta, str):
                                raise StreamInterrupted("模型流式内容格式无效")
                            saw_content = True
                            yield {"delta": delta}
                break
        except ApiError as error:
            error.observation = token_observation(
                usage, request_id, int((time.monotonic() - started) * 1000)
            )
            raise
        except httpx.HTTPError:
            error = StreamInterrupted(f"{label}连接失败，请稍后重试")
            error.observation = token_observation(
                usage, request_id, int((time.monotonic() - started) * 1000)
            )
            raise error from None
    observation = token_observation(usage, request_id, int((time.monotonic() - started) * 1000))
    try:
        if not done_marker and not finish_reason:
            raise StreamInterrupted()
        check_finish_reason(finish_reason)
        if not saw_content:
            raise ApiError(502, 50201, "模型未返回有效回答，请重试")
    except ApiError as error:
        error.observation = observation
        raise
    yield {"usage": usage or {}, **observation}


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
    async with aclosing(
        stream_openai_compat(base_url.rstrip("/") + "/chat/completions", api_key, payload)
    ) as response:
        async for chunk in response:
            yield chunk


class ModelCatalog(list):
    def __init__(self):
        super().__init__()
        self.details = []


def _catalog_rows(data) -> list:
    """兼容 OpenAI、New API 和部分中转站的模型目录响应结构。"""
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        return []
    for key in ("data", "models", "items"):
        rows = data.get(key)
        if isinstance(rows, list):
            return rows
    return []


def _append_catalog_rows(models: ModelCatalog, rows: list, is_anthropic: bool) -> None:
    for row in rows:
        if len(models) >= 5000:
            return
        mid = row.get("id") if isinstance(row, dict) else None
        if not isinstance(mid, str) or not 0 < len(mid) <= 120 or mid in models:
            continue
        models.append(mid)
        capabilities = row.get("capabilities") if isinstance(row.get("capabilities"), dict) else {}
        context = row.get("context_length") or row.get("context_window") or row.get("max_model_len")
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
                "context_length": context
                if isinstance(context, int)
                and not isinstance(context, bool)
                and 0 < context <= 10000000
                else None,
                "supports_images": vision if isinstance(vision, bool) else None,
                "supports_tools": tools if isinstance(tools, bool) else None,
            }
        )


async def fetch_models(
    base_url: str, api_key: str, provider: str | None = None, settings=None
) -> list:
    """用用户 Key 实时拉取模型列表；失败由调用方降级为手填。

    Claude 走 Anthropic 原生 GET /v1/models（x-api-key + anthropic-version），
    并按 has_more/last_id 翻页；其余服务商走 OpenAI 兼容 GET /models。
    目录不截断前 200 条，最多保留 5000 个去重后的模型，兼容 data/models/顶层数组。
    """
    is_anthropic = _uses_anthropic(provider)
    url = base_url.rstrip("/") + ("/v1/models" if is_anthropic else "/models")
    headers = (
        _anthropic_headers(api_key) if is_anthropic else {"Authorization": "Bearer " + api_key}
    )
    models = ModelCatalog()
    extensions = {}
    if settings is not None:
        # 出口钉 IP：解析校验一次后用已校验地址连接，防 DNS rebinding TOCTOU。
        from .outbound import pinned_target

        try:
            url, host_header, sni = pinned_target(settings, url)
        except ApiError:
            return failed_catalog("AI_UPSTREAM_ERROR")
        headers = {**headers, "Host": host_header}
        if sni:
            extensions = {"sni_hostname": sni}
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(8, connect=5), trust_env=False
        ) as client:
            after = None
            while True:
                params = None
                if is_anthropic:
                    params = {"limit": 100}
                    if after:
                        params["after_id"] = after
                resp = await client.get(url, headers=headers, params=params, extensions=extensions)
                if resp.status_code != 200:
                    if models:
                        break
                    status = resp.status_code
                    code = {
                        401: "AI_KEY_INVALID",
                        403: "AI_KEY_INVALID",
                        402: "AI_NO_QUOTA",
                        404: "AI_NO_MODELS_API",
                        405: "AI_NO_MODELS_API",
                        429: "AI_RATE_LIMITED",
                    }.get(status, "AI_UPSTREAM_ERROR")
                    return failed_catalog(code, resp.headers.get("Retry-After"))
                data = resp.json()
                rows = _catalog_rows(data)
                if not rows:
                    break
                _append_catalog_rows(models, rows, is_anthropic)
                if not is_anthropic or not isinstance(data, dict) or not data.get("has_more"):
                    break
                next_id = data.get("last_id") or data.get("next_id")
                if not isinstance(next_id, str) or not next_id or next_id == after:
                    break
                after = next_id
                if len(models) >= 5000:
                    break
        return models if models else failed_catalog("AI_MODELS_EMPTY")
    except httpx.TimeoutException:
        return failed_catalog("AI_UPSTREAM_TIMEOUT")
    except (httpx.HTTPError, ValueError):
        return failed_catalog("AI_UPSTREAM_ERROR")


CATALOG_ERRORS = {
    "AI_KEY_INVALID": "API密钥无效，或该账号无权读取模型列表，可手动填写模型ID",
    "AI_NO_QUOTA": "供应商报告额度不足，请检查账单，也可手动填写模型ID",
    "AI_NO_MODELS_API": "该服务商不支持模型目录接口，请手动填写模型ID",
    "AI_MODELS_EMPTY": "供应商返回空目录，请手动填写模型ID",
    "AI_UPSTREAM_TIMEOUT": "供应商响应超时，可重试或手动填写模型ID",
    "AI_RATE_LIMITED": "供应商请求限流，请稍后重试或手动填写模型ID",
    "AI_UPSTREAM_ERROR": "供应商暂不可用，可重试或手动填写模型ID",
}


def failed_catalog(code, retry=None):
    result = ModelCatalog()
    result.error = {"code": code, "message": CATALOG_ERRORS[code]}
    if retry and str(retry).isdigit():
        result.error["retry_after"] = min(int(retry), 3600)
    return result
