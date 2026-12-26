from datetime import timedelta

from sqlalchemy import func, select, update

from app.errors import ApiError
from app.models.ai import AIPlatformAttempt, AIPlatformAudit, AIPlatformStatementEntry
from app.time import utcnow


def daily_budget(db, settings, now):
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    currency = settings.ai_probe_currency
    attempts, reserved, mismatches = db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(AIPlatformAttempt.reserved_cost_minor), 0),
            func.count().filter(AIPlatformAttempt.reserved_currency != currency),
        ).where(AIPlatformAttempt.created_at >= start)
    ).one()
    exceeded = bool(
        db.scalar(
            select(AIPlatformAttempt.id)
            .where(
                AIPlatformAttempt.created_at >= start,
                AIPlatformAttempt.estimated_cost_minor > AIPlatformAttempt.reserved_cost_minor,
            )
            .limit(1)
        )
    )
    # A matched audit event marks the first match even if the bill was entered on an earlier day.
    statement_exceeded = bool(
        db.scalar(
            select(AIPlatformAudit.id)
            .join(
                AIPlatformStatementEntry,
                AIPlatformStatementEntry.id
                == AIPlatformAudit.changes["statement_entry_id"].as_integer(),
            )
            .join(
                AIPlatformAttempt,
                AIPlatformAttempt.id == AIPlatformStatementEntry.attempt_id,
            )
            .where(
                AIPlatformAudit.action == "supplier.statement",
                AIPlatformAudit.created_at >= start,
                AIPlatformAudit.created_at < start + timedelta(days=1),
                AIPlatformAudit.changes["attempt_id"].as_integer() == AIPlatformAttempt.id,
                AIPlatformStatementEntry.amount_minor > AIPlatformAttempt.reserved_cost_minor,
            )
            .limit(1)
        )
    )
    return {
        "enabled": bool(
            settings.ai_probe_daily_limit and settings.ai_probe_daily_budget_minor and currency
        ),
        "daily_limit": settings.ai_probe_daily_limit,
        "attempts": attempts,
        "daily_budget_minor": settings.ai_probe_daily_budget_minor,
        "reserved_minor": None if mismatches else reserved,
        "currency": currency or None,
        "estimate_exceeded": exceeded,
        "statement_exceeded": statement_exceeded,
        "max_concurrency": settings.ai_probe_max_concurrency,
    }


def reserve(db, settings, actor_id, model, capability):
    """The caller holds the configuration lock through this reservation's commit."""
    now = utcnow()
    budget = daily_budget(db, settings, now)
    if budget["attempts"] >= budget["daily_limit"]:
        raise ApiError(429, 42921, "管理员探测日限额已停用或用尽")
    maximum = model.probe_max_cost_minor
    currency = settings.ai_probe_currency
    if (
        not maximum
        or not currency
        or not settings.ai_probe_daily_budget_minor
        or not model.supplier_rates
        or model.supplier_rates["currency"] != currency
    ):
        raise ApiError(409, 40921, "管理员探测需要同币种的供应商费率和运维预算")
    if (
        budget["reserved_minor"] is None
        or budget["reserved_minor"] + maximum > budget["daily_budget_minor"]
    ):
        raise ApiError(429, 42921, "管理员探测成本预算已用尽")
    if budget["estimate_exceeded"]:
        raise ApiError(429, 42921, "探测估算成本超过预留，运维探测已暂停")
    if budget["statement_exceeded"]:
        raise ApiError(429, 42921, "供应商账单成本超过预留，运维探测已暂停")
    in_flight = db.scalar(
        select(func.count())
        .select_from(AIPlatformAttempt)
        .where(
            AIPlatformAttempt.status == "dispatching",
            AIPlatformAttempt.created_at > now - timedelta(minutes=2),
        )
    )
    if in_flight >= settings.ai_probe_max_concurrency:
        raise ApiError(429, 42921, "管理员探测并发已满")
    db.execute(
        update(AIPlatformAttempt)
        .where(
            AIPlatformAttempt.status == "dispatching",
            AIPlatformAttempt.created_at <= now - timedelta(minutes=2),
        )
        .values(status="unknown", error="attempt_expired")
    )
    attempt = AIPlatformAttempt(
        actor_id=actor_id,
        connection_id=model.connection_id,
        model_id=model.id,
        capability=capability,
        supplier_rates=model.supplier_rates,
        reserved_cost_minor=maximum,
        reserved_currency=currency,
    )
    db.add(attempt)
    db.commit()
    return attempt
