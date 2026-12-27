import time

from app.errors import ApiError
from app.modules.account.services.workspace import commit_workspace, require_locked_workspace
from app.modules.ai.services import ai_probe_budget
from app.modules.ai.services.ai_model_governance import (
    get_model,
    lock_configuration,
    record_change,
    remove_route,
    routing_view,
)
from app.modules.ai.services.ai_platform_connections import get_connection, open_provider
from app.modules.ai.services.ai_providers import ProviderError


def probe(db, request, actor_id, model_id, capability):
    settings = request.app.state.settings
    lock_configuration(db)
    model = get_model(db, model_id)
    if model.status == "disabled" or capability not in model.capabilities:
        raise ApiError(409, 40921, "模型已停用或未登记该能力")
    connection = get_connection(db, model.connection_id)
    provider = open_provider(connection, settings)
    model_revision, connection_revision = model.revision, connection.revision
    provider_model_id = model.provider_model_id
    attempt = ai_probe_budget.reserve(db, settings, actor_id, model, capability)
    # 探测可能产生费用。提交预算预占时复核，不跨上游调用持有锁。
    commit_workspace(db, request)
    started = time.monotonic()
    outcome, request_id, error = "failed", None, None
    input_tokens, output_tokens, usage_details = None, None, {}
    served_model = None
    try:
        outcome, (input_tokens, output_tokens, usage_details), request_id, served_model = (
            provider.probe(provider_model_id, capability)
        )
    except ProviderError as exc:
        error = str(exc)
    latency_ms = round((time.monotonic() - started) * 1000)

    routing = lock_configuration(db)
    db.refresh(attempt)
    db.refresh(model)
    db.refresh(connection)
    # 已发出的请求必须保留真实回执。若已撤权，不得再改变模型能力和路由。
    denied = None
    try:
        require_locked_workspace(db, request)
    except ApiError as exc:
        denied = exc
    unchanged = (
        denied is None
        and attempt.status == "dispatching"
        and model.revision == model_revision
        and connection.revision == connection_revision
    )
    if not unchanged:
        attempt.status = "superseded"
    elif error in {"upstream_timeout", "upstream_protocol_error", "response_too_large"}:
        attempt.status = "unknown"
    else:
        attempt.status = outcome
    attempt.error = error or ("capability_not_verified" if outcome == "failed" else None)
    attempt.input_tokens, attempt.output_tokens = input_tokens, output_tokens
    attempt.usage_details = usage_details
    attempt.usage_quality = (
        "exact" if input_tokens is not None and output_tokens is not None else "unknown"
    )
    attempt.provider_request_id = request_id
    attempt.served_model = served_model
    attempt.latency_ms = latency_ms
    rates = attempt.supplier_rates
    if rates and attempt.usage_quality == "exact":
        amount = (
            input_tokens * rates["input_minor_per_million"]
            + output_tokens * rates["output_minor_per_million"]
        )
        attempt.estimated_cost_minor = (amount + 999_999) // 1_000_000
        attempt.currency = rates["currency"]
    if unchanged and error is None and outcome in {"succeeded", "failed"}:
        verified = outcome == "succeeded"
        before = set(model.verified_capabilities)
        after = (before | {capability}) if verified else (before - {capability})
        if before != after:
            routes_before = routing_view(routing)
            previous_status = model.status
            model.verified_capabilities = sorted(after)
            if model.status == "published" and "text" not in after:
                model.status = "unlisted"
                remove_route(routing, model_id)
            record_change(
                db,
                actor_id,
                "model.verification",
                model_id,
                {
                    "before": sorted(before),
                    "after": sorted(after),
                    "attempt_id": attempt.id,
                    "status_before": previous_status,
                    "status_after": model.status,
                    "routing_before": routes_before,
                    "routing_after": routing_view(routing),
                },
            )
    db.commit()
    if denied is not None:
        raise denied
    return attempt
