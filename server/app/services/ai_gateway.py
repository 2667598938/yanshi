"""Resolve an explicit credential channel before building or reserving a chat request."""
from contextlib import aclosing
from dataclasses import dataclass, field

from sqlalchemy import select

from ..errors import ApiError
from ..models import AIPlatformConnection, UserAIKey
from . import ai, ai_agent, ai_key, ai_model_governance
from .outbound import model_egress, validate_ai_base


@dataclass(frozen=True)
class ChatPlan:
    provider_id: str
    model: str
    endpoint: str
    supports_images: bool
    supports_tools: bool
    owner_id: int
    source: str
    ciphertext: str = field(repr=False)


def _check_features(settings, body, provider_id, *, supports_images, supports_tools):
    if body.use_tools or body.use_search:
        if not settings.ai_tools_enabled:
            raise ApiError(400, 40001, "只读工具未启用，请稍后再试")
        if provider_id == "claude":
            raise ApiError(400, 40001, "Claude 暂不支持工具调用，仅对话可用；请关闭工具后重试，或切换其他服务商")
        if not supports_tools:
            raise ApiError(400, 40001, "当前模型未启用工具能力，请在 AI 设置中确认模型支持工具，或仅发送文字")
        if body.use_search and not settings.brave_search_api_key:
            raise ApiError(400, 40001, "联网搜索尚未配置，当前不可用；可仅使用只读学习工具")
    if body.image_keys and (not settings.ai_vision_enabled or not supports_images):
        raise ApiError(400, 40001, "当前模型未启用图片能力，请切换支持图片的模型或仅发送文字")


def _check_platform(db, settings, user, body, selection, streaming):
    identity = (selection.connection_id, selection.upstream_model_id, selection.upstream_version)
    capabilities = ["text"]
    if body.image_keys:
        capabilities.append("vision")
    if body.use_tools or body.use_search:
        capabilities.append("tools")
    elif streaming:
        capabilities.append("streaming")
    for capability in capabilities:
        ai_model_governance.require_model_access(db, *identity, user=user, capability=capability)
    provider = db.scalar(select(AIPlatformConnection.provider_id).where(
        AIPlatformConnection.connection_id == selection.connection_id))
    _check_features(settings, body, provider, supports_images=True, supports_tools=True)
    raise ApiError(409, 40920, "平台模型计量与结算尚未启用")


def resolve_chat(db, settings, user, body, *, app_secret, streaming=False):
    source = body.source
    selected = body.platform_model
    if source == "platform" and selected is not None:
        _check_platform(db, settings, user, body, selected, streaming)
    if source not in (None, "user_byok") or selected is not None:
        raise ApiError(400, 40001, "模型来源与选择不匹配")
    row = db.get(UserAIKey, user.id)
    if row is None:
        raise ApiError(400, 40011, "请先配置本人AI服务商密钥")
    _require_byok_master(settings, app_secret)
    endpoint = validate_ai_base(settings, row.base_url)
    _check_features(settings, body, row.provider,
                    supports_images=row.supports_images, supports_tools=row.supports_tools)
    return ChatPlan(provider_id=row.provider, model=row.model or ai.default_model(row.provider),
                    endpoint=endpoint, supports_images=bool(row.supports_images),
                    supports_tools=bool(row.supports_tools and row.provider != "claude"),
                    owner_id=user.id, source="user_byok", ciphertext=row.key_cipher)


def _require_byok_master(settings, app_secret):
    if settings.environment == "production":
        ai_key.require_credential_keyring(settings, app_secret, scope="user")


def unlock_byok_credential(settings, app_secret, ciphertext, *, user_id):
    _require_byok_master(settings, app_secret)
    return ai_key.decrypt_legacy_user_key(settings, app_secret, ciphertext, user_id=user_id)


def _credential(plan, settings, app_secret):
    if plan.source != "user_byok":
        raise ApiError(409, 40901, "模型来源无法执行")
    return unlock_byok_credential(settings, app_secret, plan.ciphertext, user_id=plan.owner_id)


async def complete_chat(plan, body, messages, db, settings, app_secret):
    secret = _credential(plan, settings, app_secret)
    with model_egress(settings, plan.endpoint):
        if body.use_tools or body.use_search:
            return await ai_agent.run_agent(plan.endpoint, secret, plan.model, messages, db, settings, plan.owner_id,
                                            search=bool(body.use_search), scene=body.scene, provider=plan.provider_id)
        return await ai.call_model(plan.provider_id, plan.endpoint, secret, plan.model, messages, settings.ai_max_tokens)


async def stream_chat(plan, body, messages, db, settings, app_secret):
    if body.use_tools or body.use_search:
        result = await complete_chat(plan, body, messages, db, settings, app_secret)
        yield {"delta": result["content"]}
        yield {"result": result}
        return
    secret = _credential(plan, settings, app_secret)
    stream = ai.stream_model(plan.provider_id, plan.endpoint, secret, plan.model, messages, settings.ai_max_tokens)
    async with aclosing(stream):
        while True:
            with model_egress(settings, plan.endpoint):
                chunk = await anext(stream, None)
            if chunk is None:
                break
            yield chunk


async def discover_models(settings, provider_id, endpoint, credential, *, client=None):
    if client is not None:
        return await ai.fetch_models(endpoint, credential, provider_id, client=client)
    with model_egress(settings, endpoint):
        return await ai.fetch_models(endpoint, credential, provider_id)
