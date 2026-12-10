from uuid import uuid4

from sqlalchemy import select

from ..errors import ApiError
from ..models import User
from ..models.ai import AIPlatformModel, AIPlatformModelGrant
from ..time import utcnow
from .ai_model_governance import (
    get_model,
    lock_configuration,
    record_change,
    remove_route,
    routing_view,
)
from .ai_platform_connections import get_connection, open_provider
from .ai_providers import ProviderError


def model_view(row):
    return {
        "id": row.id,
        "connection_id": row.connection_id,
        "provider_model_id": row.provider_model_id,
        "name": row.name,
        "capabilities": row.capabilities,
        "verified_capabilities": row.verified_capabilities,
        "status": row.status,
        "access": row.access,
        "supplier_rates": row.supplier_rates,
        "supplier_pricing_draft": row.supplier_pricing_draft,
        "user_credit_pricing": row.user_credit_pricing,
        "probe_max_cost_minor": row.probe_max_cost_minor,
    }


def discover(db, settings, actor_id, connection_id):
    connection = get_connection(db, connection_id)
    provider = open_provider(connection, settings)
    revision = connection.revision
    db.rollback()
    try:
        results = provider.discover()
    except ProviderError:
        raise ApiError(502, 50221, "供应商模型发现失败") from None
    lock_configuration(db)
    connection = get_connection(db, connection_id)
    if not connection.enabled or connection.revision != revision:
        raise ApiError(409, 40921, "连接配置已变更，请重试")
    existing = {
        row.provider_model_id: row
        for row in db.scalars(
            select(AIPlatformModel).where(AIPlatformModel.connection_id == connection_id)
        )
    }
    found, created = [], []
    for provider_id, name in sorted(results.items()):
        row = existing.get(provider_id)
        if row is None:
            row = AIPlatformModel(
                id=str(uuid4()),
                connection_id=connection_id,
                provider_model_id=provider_id,
                name=name,
            )
            db.add(row)
            created.append(row.id)
        found.append(row)
    db.flush()
    record_change(
        db,
        actor_id,
        "model.discover",
        connection_id,
        {"created_model_ids": created, "discovered": len(found)},
    )
    view = [model_view(row) for row in found]
    db.commit()
    return view


def register(db, actor_id, body):
    lock_configuration(db)
    connection = get_connection(db, body.connection_id)
    fields = body.model_dump()
    fields["capabilities"] = sorted(set(fields["capabilities"]))
    if db.scalar(
        select(AIPlatformModel.id).where(
            AIPlatformModel.connection_id == connection.id,
            AIPlatformModel.provider_model_id == body.provider_model_id,
        )
    ):
        raise ApiError(409, 40921, "连接已登记该供应商模型")
    row = AIPlatformModel(id=str(uuid4()), **fields)
    db.add(row)
    db.flush()
    view = model_view(row)
    record_change(db, actor_id, "model.create", row.id, {"after": view})
    db.commit()
    return view


def update(db, actor_id, model_id, body):
    routing = lock_configuration(db)
    row = get_model(db, model_id)
    before = model_view(row)
    routes_before = routing_view(routing)
    fields = body.model_dump(exclude_unset=True)
    # 模型身份（连接/供应商模型 ID）变更后旧探测结论失效：清除 verified 并下架，
    # 须重新探测后才能再次 published。当前 API schema 不开放这两字段，
    # 此处为服务层纵深防御，防止未来 schema 放开时绕过。
    identity_changed = any(
        field in fields and fields[field] != getattr(row, field)
        for field in ("connection_id", "provider_model_id")
    )
    if identity_changed:
        connection = get_connection(db, fields.get("connection_id", row.connection_id))
        duplicate = db.scalar(
            select(AIPlatformModel.id).where(
                AIPlatformModel.connection_id == connection.id,
                AIPlatformModel.provider_model_id
                == fields.get("provider_model_id", row.provider_model_id),
                AIPlatformModel.id != row.id,
            )
        )
        if duplicate:
            raise ApiError(409, 40921, "连接已登记该供应商模型")
    if "capabilities" in fields:
        fields["capabilities"] = sorted(set(fields["capabilities"]))
        row.verified_capabilities = sorted(
            set(row.verified_capabilities) & set(fields["capabilities"])
        )
    for field, value in fields.items():
        setattr(row, field, value)
    if identity_changed:
        row.verified_capabilities = []
        if row.status == "published":
            row.status = "draft"
    if row.status == "published":
        if "text" not in row.verified_capabilities:
            raise ApiError(409, 40921, "上架前必须通过文本能力探测")
        if (
            fields.get("status") == "published"
            and not get_connection(db, row.connection_id).enabled
        ):
            raise ApiError(409, 40921, "只能上架已启用连接中的模型")
    if row.status != "published":
        remove_route(routing, row.id)
    if fields.keys() != {"supplier_pricing_draft"}:
        row.revision += 1
    view = model_view(row)
    record_change(
        db,
        actor_id,
        "model.update",
        row.id,
        {
            "before": before,
            "after": view,
            "routing_before": routes_before,
            "routing_after": routing_view(routing),
        },
    )
    db.commit()
    return view


def update_user_credit_pricing(db, actor_id, model_id, *, draft=None, expected_version=None):
    lock_configuration(db)
    row = get_model(db, model_id)
    previous = row.user_credit_pricing or {}
    if draft is not None:
        updated = {**previous, "draft": {**draft, "version": str(uuid4())}}
        action = "model.user_credit_draft"
    else:
        draft = previous.get("draft")
        if draft is None or draft["version"] != expected_version:
            raise ApiError(409, 40921, "价目草稿已变更，请刷新后重新确认发布")
        updated = {
            "draft": None,
            "published": {**draft, "effective_at": utcnow().isoformat() + "Z"},
        }
        action = "model.user_credit_publish"
    row.user_credit_pricing = updated
    record_change(db, actor_id, action, row.id, {"before": previous, "after": updated})
    db.commit()
    return updated


def grant(db, actor_id, model_id, user_id, allowed):
    lock_configuration(db)
    get_model(db, model_id)
    user = db.get(User, user_id)
    if user is None or user.status == "deleted":
        raise ApiError(404, 40421, "用户不存在")
    row = db.get(AIPlatformModelGrant, (model_id, user_id))
    if allowed and row is None:
        db.add(AIPlatformModelGrant(model_id=model_id, user_id=user_id))
    if not allowed and row is not None:
        db.delete(row)
    record_change(
        db,
        actor_id,
        "model.grant",
        model_id,
        {"user_id": user_id, "before": row is not None, "after": allowed},
    )
    db.commit()
    return {"allowed": allowed}
