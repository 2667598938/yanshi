"""Resolve only authorized text models. A UUID is always a pinned selection."""

from ..errors import ApiError
from ..models.ai import AIPlatformConnection, AIPlatformModel
from . import ai_gateway, ai_model_governance, ai_traffic


def require_text_access(db, user_id, *model_ids):
    models = ai_model_governance.catalog(db, user_id)["models"]
    eligible = {item["id"] for item in models if "text" in item["capabilities"]}
    if not eligible.issuperset(model_ids):
        raise ApiError(403, 40321, "该模型当前未发布或未授权")


def select_model(db, user_id, selection, at):
    # Shared with dispatch and administration. Checking a quote consumes no traffic slot.
    ai_model_governance.lock_configuration(db)
    if selection != "auto":
        require_text_access(db, user_id, str(selection))
        model = db.get(AIPlatformModel, str(selection))
        connection = db.get(AIPlatformConnection, model.connection_id)
        if ai_traffic.blocked(connection, at):
            raise ApiError(429, 42927, "所选模型正在冷却或限流，请稍后重试")
        return model, {}
    catalog = ai_gateway.user_catalog(db, user_id)
    primary, backup = catalog["default_model_id"], catalog["fallback_model_id"]
    if not primary:
        raise ApiError(403, 40321, "暂无已授权的文本模型")
    reason = None
    for candidate in (primary, backup):
        if candidate is None:
            continue
        model = db.get(AIPlatformModel, candidate)
        connection = db.get(AIPlatformConnection, model.connection_id)
        blocked = ai_traffic.blocked(connection, at)
        if not blocked:
            route = {
                "automatic": True,
                "primary_id": primary,
                "backup_id": backup,
                "route_reason": reason,
                "model_name": model.name,
            }
            if backup and candidate == primary:
                standby = db.get(AIPlatformModel, backup)
                channel = db.get(AIPlatformConnection, standby.connection_id)
                route["backup_model_revision"] = standby.revision
                route["backup_connection_revision"] = channel.revision
            return model, route
        reason = blocked
    raise ApiError(429, 42927, "可用渠道正在冷却或限流，请稍后重试")


def view(model_id, policy):
    if not policy.get("automatic"):
        return {}
    return {
        "routing_mode": "auto",
        "model_id": model_id,
        "model_name": policy["model_name"],
        "fallback_used": bool(policy.get("route_reason")),
    }


def audit(db, run):
    if run.policy.get("route_reason"):
        ai_model_governance.record_change(
            db,
            run.user_id,
            "routing.fallback",
            run.id,
            {
                "reason": run.policy["route_reason"],
                "from_model_id": run.policy["primary_id"],
                "to_model_id": run.model_id,
            },
        )


def priced_like(policy, replacement):
    # Preserve the exact quoted user tariff and the maximum output already reserved.
    fields = ("input_units", "output_units", "input_units_per_million", "output_units_per_million")
    return replacement["max_output"] >= policy["max_output"] and all(
        policy.get(field) == replacement.get(field) for field in fields
    )
