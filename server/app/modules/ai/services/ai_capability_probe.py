import time

from app.errors import ApiError
from app.modules.account.services.workspace import commit_workspace, require_locked_workspace
from app.modules.ai.services.ai_platform_connections import get_connection, open_provider
from app.modules.ai.services.ai_providers import ProviderError
from app.time import utcnow

from . import ai_probe_budget, ai_traffic
from .ai_model_governance import (
    get_model,
    lock_configuration,
    record_change,
    remove_route,
    routing_view,
)


def probe(db, request, actor_id, model_id, capability, max_output_tokens=None):
    settings = request.app.state.settings
    lock_configuration(db)
    model = get_model(db, model_id)
    if model.status == "disabled" or capability not in model.capabilities:
        raise ApiError(409, 40921, "模型已停用或未登记该能力")
    connection = get_connection(db, model.connection_id)
    provider = open_provider(connection, settings)
    model_revision, connection_revision = model.revision, connection.revision
    provider_model_id = model.provider_model_id
    limit = max_output_tokens or 32
    if limit > 32:
        rates = model.supplier_rates
        # Bound the known short synthetic prompt plus message framing. Never enlarge the hold.
        if (
            not rates
            or not model.probe_max_cost_minor
            or (
                128 * rates["input_minor_per_million"] + limit * rates["output_minor_per_million"]
                > model.probe_max_cost_minor * 1_000_000
            )
        ):
            raise ApiError(409, 40921, "文本探测预计费用超过单次上限")
        record_change(
            db,
            actor_id,
            "model.probe_limit",
            model_id,
            {"capability": capability, "max_output_tokens": limit},
        )
    # Under the configuration lock, one instant owns both the minute and UTC day.
    admitted_at = utcnow()
    epoch = ai_traffic.admit(
        connection, admitted_at, min(60, settings.ai_generation_timeout_seconds)
    )
    attempt = ai_probe_budget.reserve(db, settings, actor_id, model, capability, now=admitted_at)
    commit_workspace(db, request)
    started = time.monotonic()
    outcome, request_id, error = "failed", None, None
    input_tokens, output_tokens, usage_details = None, None, {}
    served_model = None
    try:
        outcome, (input_tokens, output_tokens, usage_details), request_id, served_model = (
            provider.probe(provider_model_id, capability, max_output_tokens=limit)
        )
    except ProviderError as exc:
        error = str(exc)
        request_id = getattr(exc, "request_id", None)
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
    transient = error in {
        "upstream_timeout",
        "upstream_rate_limited",
        "upstream_unavailable",
        "connect_failed",
        "dns_failed",
        "upstream_protocol_error",
        "upstream_incomplete",
        "response_too_large",
    }
    if connection.revision == connection_revision:
        reason = "provider_unavailable" if transient else "probe_failed" if error else None
        ai_traffic.observe(db, connection, epoch, reason, actor_id, utcnow())
    if not unchanged:
        attempt.status = "superseded"
    elif transient or error == "upstream_interrupted":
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
