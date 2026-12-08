"""Authenticated audio via the authorized gateway target."""

import asyncio
import json
from pathlib import Path

import httpx

from ..errors import ApiError


MAX_AUDIO_BYTES = 8 * 1024 * 1024
MAX_TRANSCRIPT_BYTES = 128 * 1024
FORMATS = {
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "webm": "audio/webm",
    "m4a": "audio/mp4",
    "mp4": "audio/mp4",
}


def validate_audio(filename, data):
    extension = Path(filename).suffix.lower().lstrip(".")
    if not data or len(data) > MAX_AUDIO_BYTES:
        raise ApiError(413, 41301, "音频为空或超过 8 MB")
    signatures = {
        "wav": data.startswith(b"RIFF") and data[8:12] == b"WAVE",
        "mp3": data.startswith(b"ID3")
        or (len(data) > 1 and data[0] == 255 and data[1] & 224 == 224),
        "webm": data.startswith(b"\x1a\x45\xdf\xa3"),
        "m4a": data[4:8] == b"ftyp",
        "mp4": data[4:8] == b"ftyp",
    }
    if extension not in FORMATS or not signatures[extension]:
        raise ApiError(415, 41501, "仅支持有效的 WAV、MP3、WebM、M4A 或 MP4 音频")
    return f"recording.{extension}", FORMATS[extension]


async def audio_request(target, endpoint, limit, expected_media, **payload):
    # Only advertise capabilities verified by the gateway; text compatibility by itself says nothing about audio.
    if (
        target.provider not in {"openai", "openai_compatible"}
        or target.base_url.rstrip("/") != "https://api.openai.com/v1"
    ):
        raise ApiError(503, 50301, "当前服务商未接入语音能力")
    if not target.api_key:
        raise ApiError(503, 50301, "语音服务商凭据未配置")
    try:
        async with asyncio.timeout(45):
            async with httpx.AsyncClient(
                timeout=30, trust_env=False, follow_redirects=False
            ) as client:
                async with client.stream(
                    "POST",
                    target.base_url.rstrip("/") + endpoint,
                    headers={"Authorization": f"Bearer {target.api_key}"},
                    **payload,
                ) as response:
                    hints = {
                        401: "语音服务商凭据无效",
                        403: "当前账号缺少语音模型权限",
                        404: "语音模型或接口不可用",
                        429: "语音服务商额度不足或请求过多",
                    }
                    if response.status_code != 200:
                        raise ApiError(
                            502, 50201, hints.get(response.status_code, "语音服务暂时不可用")
                        )
                    if (
                        response.headers.get("content-type", "").split(";")[0].lower()
                        != expected_media
                    ):
                        raise ApiError(502, 50201, "语音服务返回了未知响应格式")
                    output = bytearray()
                    async for chunk in response.aiter_bytes(chunk_size=8192):
                        output.extend(chunk)
                        if len(output) > limit:
                            raise ApiError(502, 50201, "语音服务响应超出大小限制")
                    if not output:
                        raise ApiError(502, 50201, "语音服务未返回有效内容")
                    return bytes(output)
    except (httpx.HTTPError, TimeoutError):
        raise ApiError(502, 50201, "语音服务连接失败或超时") from None


async def transcribe(target, filename, data):
    name, media = validate_audio(filename, data)
    raw = await audio_request(
        target,
        "/audio/transcriptions",
        MAX_TRANSCRIPT_BYTES,
        "application/json",
        files={"file": (name, data, media)},
        data={"model": target.model, "response_format": "json"},
    )
    try:
        text = json.loads(raw)["text"]
        if not isinstance(text, str) or not text.strip():
            raise ValueError()
        return text.strip()
    except (KeyError, TypeError, ValueError):
        raise ApiError(502, 50201, "语音服务未返回有效转写") from None


async def synthesize(target, text):
    return await audio_request(
        target,
        "/audio/speech",
        MAX_AUDIO_BYTES,
        "audio/mpeg",
        json={"model": target.model, "input": text, "voice": "alloy", "response_format": "mp3"},
    )
