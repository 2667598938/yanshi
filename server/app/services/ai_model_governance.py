from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from ..errors import ApiError
from ..models.ai import (
    AIPlatformAudit,
    AIPlatformConnection,
    AIPlatformModel,
    AIPlatformModelGrant,
    AIPlatformRouting,
)


def lock_configuration(db):
    # The singleton is also a cross-worker lock for short configuration and dispatch transactions.
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    db.execute(insert(AIPlatformRouting).values(id=1).on_conflict_do_nothing(index_elements=["id"]))
    return db.get(AIPlatformRouting, 1, with_for_update=True, populate_existing=True)


def record_change(db, actor_id, action, resource_id, changes):
    db.add(
        AIPlatformAudit(actor_id=actor_id, action=action, resource_id=resource_id, changes=changes)
    )


def routing_view(row):
    return {
        "default_model_id": row.default_model_id if row else None,
        "fallback_model_id": row.fallback_model_id if row else None,
    }


def remove_route(routing, model_id):
    if routing.default_model_id == model_id:
        routing.default_model_id = None
    if routing.fallback_model_id == model_id:
        routing.fallback_model_id = None


def get_model(db, model_id):
    model = db.get(AIPlatformModel, model_id)
    if model is None or db.get(AIPlatformConnection, model.connection_id).deleted_at:
        raise ApiError(404, 40421, "模型不存在")
    return model


def set_routing(db, actor_id, body):
    routing = lock_configuration(db)
    before = routing_view(routing)
    for model_id in (body.default_model_id, body.fallback_model_id):
        if model_id is None:
            continue
        model = get_model(db, model_id)
        connection = db.get(AIPlatformConnection, model.connection_id)
        if model.status != "published" or not connection.enabled:
            raise ApiError(409, 40921, "只能将已上架且可用的模型设为默认或备用")
    if body.default_model_id and body.default_model_id == body.fallback_model_id:
        raise ApiError(400, 40021, "默认和备用模型必须不同")
    routing.default_model_id = body.default_model_id
    routing.fallback_model_id = body.fallback_model_id
    after = routing_view(routing)
    record_change(db, actor_id, "routing.update", "routing", {"before": before, "after": after})
    db.commit()
    return after


def catalog(db, user_id):
    grant = exists().where(
        AIPlatformModelGrant.model_id == AIPlatformModel.id, AIPlatformModelGrant.user_id == user_id
    )
    rows = db.scalars(
        select(AIPlatformModel)
        .join(AIPlatformConnection)
        .where(
            AIPlatformConnection.enabled.is_(True),
            AIPlatformConnection.deleted_at.is_(None),
            AIPlatformModel.status == "published",
            (AIPlatformModel.access == "all") | grant,
        )
        .order_by(AIPlatformModel.name, AIPlatformModel.id)
    ).all()
    routing = routing_view(db.get(AIPlatformRouting, 1))
    ids = {row.id for row in rows}
    return {
        "models": [
            {"id": row.id, "name": row.name, "capabilities": row.verified_capabilities}
            for row in rows
        ],
        **{key: value if value in ids else None for key, value in routing.items()},
    }
