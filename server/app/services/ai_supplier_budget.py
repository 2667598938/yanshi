"""Optional wallet supplier limits, using the existing run and statement ledger.

Snapshots are reservations, never inferred supplier payments or user credit prices.
All admission and snapshot mutations run under the shared configuration lock.
"""

from datetime import timedelta

from sqlalchemy import and_, case, func, or_, select

from ..errors import ApiError
from ..models import Config
from ..models.ai import (
    AIPlatformAudit,
    AIPlatformConnection,
    AIPlatformModel,
    AIPlatformStatementEntry,
    AIWalletRun,
)
from .ai_free_budget import read_policy
from .ai_model_governance import lock_configuration

PREFIX = "ai_supplier_limits:"


def configured(db):
    return (
        db.scalar(
            select(Config.config_key)
            .where(Config.config_key.startswith(PREFIX, autoescape=True))
            .limit(1)
        )
        is not None
    )


def configuration(db, settings):
    enabled = configured(db)
    models = db.scalars(
        select(AIPlatformModel)
        .join(AIPlatformConnection)
        .where(
            AIPlatformModel.status == "published",
            AIPlatformConnection.enabled.is_(True),
            AIPlatformConnection.deleted_at.is_(None),
        )
    ).all()
    issues = []
    count = 0
    for model in models:
        if "text" not in model.verified_capabilities:
            continue
        count += 1
        gaps = []
        if (model.user_credit_pricing or {}).get("published") is None:
            gaps.append("fixed_credit_fallback")
        if model.supplier_rates is None:
            gaps.append("supplier_rates_missing")
        if not enabled:
            gaps.append("supplier_budget_not_configured")
        else:
            try:
                policies(db, model.connection_id, model.id)
            except ApiError:
                gaps.append("supplier_budget_incomplete_or_paused")
        if gaps:
            issues.append({"model_id": model.id, "name": model.name, "issues": gaps})
    return {
        "wallet_enabled": settings.ai_isolated_wallet_ready,
        "billing_mode": "free" if settings.ai_isolated_free_enabled else "credits",
        "supplier_limits_configured": enabled,
        "published_text_models": count,
        "models_with_gaps": issues,
    }


def policies(db, connection_id, model_id):
    try:
        rows = [
            read_policy(db, PREFIX + suffix)
            for suffix in ("platform", f"connection:{connection_id}", f"model:{model_id}")
        ]
    except (ValueError, TypeError) as exc:
        raise ApiError(409, 40928, "供应商预算数据异常", detail="budget_invalid") from exc
    if any(not isinstance(row, dict) or not row for row in rows):
        raise ApiError(409, 40928, "供应商支出预算未配置完整", detail="budget_missing")
    if any(row.get("paused") for row in rows):
        raise ApiError(409, 40928, "供应商支出预算已暂停", detail="budget_paused")
    currency, ceiling = rows[0].get("currency"), rows[-1].get("max_request_minor")
    if (
        not isinstance(currency, str)
        or len(currency) != 3
        or type(ceiling) is not int
        or ceiling <= 0
        or any(
            row.get("currency") != currency
            or type(row.get("daily_minor")) is not int
            or row["daily_minor"] < 0
            for row in rows
        )
    ):
        raise ApiError(
            409, 40928, "供应商支出需要同币种的三级预算和单次成本上限", detail="budget_invalid"
        )
    return rows, currency, ceiling


def _overrun(db, at):
    audit, bill, run = AIPlatformAudit, AIPlatformStatementEntry, AIWalletRun
    start = at.replace(hour=0, minute=0, second=0, microsecond=0)
    return (
        db.scalar(
            select(audit.id)
            .join(bill, bill.id == audit.changes["statement_entry_id"].as_integer())
            .join(run, run.id == bill.wallet_run_id)
            .where(
                audit.action == "supplier.statement",
                audit.created_at >= start,
                audit.created_at < start + timedelta(days=1),
                audit.changes["wallet_run_id"].as_string() == run.id,
                bill.amount_minor > run.policy["supplier_budget"]["ceiling_minor"].as_integer(),
            )
            .limit(1)
        )
        is not None
    )


def totals(db, at, currency, *, exclude_run=None, connection_id=None, model_id=None, scoped=False):
    run, bill = AIWalletRun, AIPlatformStatementEntry
    snapshot = run.policy["supplier_budget"]
    day = snapshot["day"].as_string()
    channel = func.coalesce(snapshot["connection_id"].as_string(), AIPlatformModel.connection_id)
    money = func.coalesce(bill.amount_minor, snapshot["ceiling_minor"].as_integer())
    code = func.coalesce(bill.currency, snapshot["currency"].as_string())
    start = at.replace(hour=0, minute=0, second=0, microsecond=0)
    active = or_(
        and_(day == at.date().isoformat(), snapshot["state"].as_string() != "released"),
        # Enabling limits cannot make today's previously unprotected spend disappear.
        and_(
            day.is_(None), run.dispatched_at >= start, run.dispatched_at < start + timedelta(days=1)
        ),
    )
    query = (
        select(
            func.coalesce(func.sum(money), 0).label("total"),
            func.coalesce(func.sum(case((channel == connection_id, money), else_=0)), 0).label(
                "connection"
            ),
            func.coalesce(func.sum(case((run.model_id == model_id, money), else_=0)), 0).label(
                "model"
            ),
            func.count()
            .filter(or_(money.is_(None), code.is_(None), code != currency))
            .label("unknown"),
            func.count().label("requests"),
            func.coalesce(
                func.sum(snapshot["ceiling_minor"].as_integer()).filter(bill.id.is_(None)), 0
            ).label("held"),
            func.coalesce(func.sum(bill.amount_minor), 0).label("actual"),
            func.count(bill.id).label("statements"),
            func.count()
            .filter(run.dispatched_at.is_not(None), bill.id.is_(None))
            .label("awaiting"),
        )
        .select_from(run)
        .join(AIPlatformModel, AIPlatformModel.id == run.model_id)
        .outerjoin(
            bill,
            bill.wallet_run_id == run.id,
        )
        .where(active, run.policy["free_ai"].as_boolean().is_not(True))
    )
    if exclude_run:
        query = query.where(run.id != exclude_run)
    if scoped and connection_id:
        query = query.where(channel == connection_id)
    if scoped and model_id:
        query = query.where(run.model_id == model_id)
    return db.execute(query).one()


def check_cost(db, run, connection_id, at, ceiling=None):
    budgets, currency, configured_ceiling = policies(db, connection_id, run.model_id)
    if ceiling is None:
        ceiling = configured_ceiling
    if ceiling > configured_ceiling:
        raise ApiError(409, 40928, "供应商单次预算已收紧，请重新发起请求")
    rates = run.policy.get("supplier_rates")
    if rates:
        if rates["currency"] != currency:
            raise ApiError(409, 40928, "供应商费率与支出预算币种不一致")
        estimate = (
            run.policy["input_max"] * rates["input_minor_per_million"]
            + run.policy["max_output"] * rates["output_minor_per_million"]
            + 999_999
        ) // 1_000_000
        if estimate > ceiling:
            raise ApiError(409, 40928, "预计供应商成本超过单次预算上限")
    if _overrun(db, at):
        raise ApiError(429, 42928, "供应商账单已超过预留，今日额度扣减调用暂停")
    used = totals(
        db, at, currency, exclude_run=run.id, connection_id=connection_id, model_id=run.model_id
    )
    if used.unknown:
        raise ApiError(409, 40928, "今日存在未核实币种或成本的旧钱包请求，请先核账")
    if any(
        amount + ceiling > policy["daily_minor"]
        for amount, policy in zip(
            (used.total, used.connection, used.model),
            budgets,
            strict=True,
        )
    ):
        raise ApiError(429, 42928, "今日供应商支出预算不足")
    return currency, ceiling


def reserve(db, run, connection_id, at, *, replace_unsent=False):
    lock_configuration(db)
    old = run.policy.get("supplier_budget")
    if not old and not configured(db) and db.info["settings"].environment == "test":
        return
    currency, ceiling = check_cost(db, run, connection_id, at)
    if replace_unsent and (
        not old
        or old["state"] != "reserved"
        or old["day"] != at.date().isoformat()
        or old["currency"] != currency
        or run.provider_request_id
    ):
        raise ApiError(409, 40928, "供应商成本预留无法安全转移")
    run.policy = {
        **run.policy,
        "supplier_budget": {
            "day": at.date().isoformat(),
            "connection_id": connection_id,
            "currency": currency,
            "ceiling_minor": ceiling,
            "state": "reserved",
        },
    }


def can_dispatch_locked(db, run, at):
    """The wallet holds configuration from the time check through dispatch commit."""
    snapshot = run.policy.get("supplier_budget")
    if not snapshot:
        return db.info["settings"].environment == "test" and not configured(db)
    if snapshot["day"] != at.date().isoformat() or snapshot["state"] != "reserved":
        return False
    try:
        currency, _ = check_cost(db, run, snapshot["connection_id"], at, snapshot["ceiling_minor"])
        return currency == snapshot["currency"]
    except ApiError:
        return False


def finish(run):
    snapshot = run.policy.get("supplier_budget")
    if snapshot:
        run.policy = {
            **run.policy,
            "supplier_budget": {
                **snapshot,
                "state": "released" if run.dispatched_at is None else "awaiting_statement",
            },
        }


def summary(db, scope, target, policy, at):
    currency = policy.get("currency") if policy else None
    row = totals(
        db,
        at,
        currency,
        connection_id=target if scope == "providers" else None,
        model_id=target if scope == "models" else None,
        scoped=True,
    )
    amount = row.total
    return {
        "day": at.date().isoformat(),
        "currency": currency,
        "booked_minor": int(amount) if not row.unknown else None,
        "held_minor": int(row.held) if currency and not row.unknown else None,
        "matched_statement_minor": int(row.actual)
        if currency and not row.unknown and row.statements
        else None,
        "requests": row.requests,
        "awaiting_statement": row.awaiting,
        "unverified_requests": row.unknown,
        "statement_exceeded": _overrun(db, at),
        "warning": amount * 100 >= policy["daily_minor"] * policy["warning_percent"]
        if policy and not row.unknown
        else None,
    }
