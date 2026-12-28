from uuid import uuid4

from cryptography.exceptions import InvalidTag
from sqlalchemy import select

from ..errors import ApiError
from ..models.ai import AIPlatformConnection, AIPlatformModel
from ..time import utcnow
from . import ai_key, ai_traffic
from .ai_model_governance import lock_configuration, record_change, remove_route, routing_view
from .ai_providers import Provider, ProviderError, normalize_base_url


def get_connection(db, connection_id, *, include_deleted=False):
    connection = db.get(AIPlatformConnection, connection_id)
    if connection is None or (connection.deleted_at and not include_deleted):
        raise ApiError(404, 40421, "供应商连接不存在")
    return connection


def connection_view(row):
    return {
        "id": row.id,
        "name": row.name,
        "protocol": row.protocol,
        "base_url": row.base_url,
        "enabled": row.enabled,
        "request_profile": row.request_profile or "standard",
        "key_configured": bool(row.key_cipher),
        "traffic_policy": ai_traffic.policy(row),
        "traffic": ai_traffic.status(row, utcnow()),
    }


def _encrypt(settings, key, row):
    value = key.get_secret_value()
    if not value or any(not 33 <= ord(char) <= 126 for char in value):
        raise ApiError(400, 40021, "供应商凭据格式无效")
    return ai_key.encrypt(ai_key.platform_secret(settings), value, _aad(row))


def _aad(row):
    return f"platform-ai:{row.id}:{row.protocol}:{row.base_url}"


def open_provider(row, settings):
    if not row.enabled or row.deleted_at or not row.key_cipher:
        raise ApiError(409, 40921, "供应商连接已停用")
    secret = ai_key.platform_secret(settings)
    try:
        key = ai_key.decrypt(secret, row.key_cipher, _aad(row))
    except (InvalidTag, ValueError):
        raise ApiError(503, 50321, "供应商凭据无法读取") from None
    return Provider(
        row.protocol,
        row.base_url,
        key,
        proxy_url=settings.ai_egress_proxy_url,
        generation_timeout=settings.ai_generation_timeout_seconds,
        request_profile=row.request_profile or "standard",
    )


def check_connection(db, settings, connection_id):
    connection = get_connection(db, connection_id)
    provider = open_provider(connection, settings)
    revision = connection.revision
    db.rollback()
    try:
        catalog_count = len(provider.discover())
    except ProviderError:
        catalog_count = None
    connection = get_connection(db, connection_id)
    if not connection.enabled or connection.revision != revision:
        raise ApiError(409, 40921, "连接配置已变更，请重试")
    if catalog_count is None:
        raise ApiError(502, 50221, "供应商连接测试失败")
    return {"connection_id": connection_id, "status": "reachable", "catalog_count": catalog_count}


def _check_profile(protocol, profile):
    if protocol != "openai_compatible" and profile != "standard":
        raise ApiError(400, 40021, "此请求兼容选项仅适用于 OpenAI 兼容协议")


def create(db, settings, actor_id, body):
    lock_configuration(db)
    _check_profile(body.protocol, body.request_profile)
    row = AIPlatformConnection(
        id=str(uuid4()),
        name=body.name,
        protocol=body.protocol,
        base_url=normalize_base_url(body.base_url),
        enabled=body.enabled,
        request_profile=body.request_profile,
        traffic_policy=body.traffic_policy.model_dump(),
    )
    row.key_cipher = _encrypt(settings, body.api_key, row)
    db.add(row)
    view = connection_view(row)
    record_change(db, actor_id, "connection.create", row.id, {"after": view})
    db.commit()
    return view


def update(db, settings, actor_id, connection_id, fields, *, rotate=False):
    routing = lock_configuration(db)
    row = get_connection(db, connection_id)
    before = connection_view(row)
    routes_before = routing_view(routing)
    service_key = fields.get("api_key")
    next_url = normalize_base_url(fields["base_url"]) if "base_url" in fields else row.base_url
    next_protocol = fields.get("protocol", row.protocol)
    target_changed = (next_url, next_protocol) != (row.base_url, row.protocol)
    next_profile = fields.get(
        "request_profile", "standard" if target_changed else before["request_profile"]
    )
    _check_profile(next_protocol, next_profile)
    profile_changed = next_profile != before["request_profile"]
    if target_changed and service_key is None:
        raise ApiError(400, 40021, "变更供应商地址或协议需要重新提供凭据")
    row.base_url = next_url
    row.protocol = next_protocol
    row.request_profile = next_profile
    row.name = fields.get("name", row.name)
    row.enabled = fields.get("enabled", row.enabled)
    if service_key is not None:
        row.key_cipher = _encrypt(settings, service_key, row)
    next_policy = {**before["traffic_policy"], **fields.get("traffic_policy", {})}
    policy_changed = next_policy != before["traffic_policy"]
    if policy_changed:
        row.traffic_policy = next_policy
    if (
        service_key is not None
        or profile_changed
        or before["enabled"] != row.enabled
        or policy_changed
    ):
        row.traffic_state = {}
        row.revision += 1
    invalidated = []
    if service_key is not None or profile_changed or not row.enabled:
        models = db.scalars(select(AIPlatformModel).where(AIPlatformModel.connection_id == row.id))
        for model in models:
            remove_route(routing, model.id)
            if service_key is not None or profile_changed:
                if model.status == "published":
                    model.status = "draft"
                if target_changed or service_key is not None:
                    model.reported_capabilities = []
                model.verified_capabilities = []
                model.revision += 1
                invalidated.append(model.id)
    result = connection_view(row)
    record_change(
        db,
        actor_id,
        "connection.rotate" if rotate else "connection.update",
        row.id,
        {
            "before": before,
            "after": result,
            "key_replaced": service_key is not None,
            "profile_changed": profile_changed,
            "invalidated_model_ids": invalidated,
            "routing_before": routes_before,
            "routing_after": routing_view(routing),
        },
    )
    db.commit()
    return result


def retire(db, actor_id, connection_id):
    """Permanently remove the credential while retaining billing and run foreign keys."""
    routing = lock_configuration(db)
    row = get_connection(db, connection_id, include_deleted=True)
    if row.deleted_at is None:
        before = routing_view(routing)
        row.enabled = False
        row.deleted_at = utcnow()
        row.key_cipher = ""
        row.traffic_state = {}
        row.revision += 1
        for model in db.scalars(
            select(AIPlatformModel).where(AIPlatformModel.connection_id == row.id)
        ):
            remove_route(routing, model.id)
            model.status = "disabled"
            model.verified_capabilities = []
            model.revision += 1
        record_change(
            db,
            actor_id,
            "connection.delete",
            row.id,
            {
                "routing_before": before,
                "routing_after": routing_view(routing),
                "after": {"enabled": False, "key_configured": False},
            },
        )
    db.commit()
    return {"id": connection_id, "deleted": True}
