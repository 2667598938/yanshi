"""Isolated free AI limits. Supplier budgets remain reserved until billing is known."""

import json
from datetime import timedelta

from sqlalchemy import case, func, select

from ..errors import ApiError
from ..models import Config
from ..models.ai import AIFreeReservation, AIPlatformAudit, AIPlatformStatementEntry
from .ai_model_governance import lock_configuration


def read_policy(db, key):
    row = db.get(Config, key, populate_existing=True)
    return json.loads(row.config_value) if row else None


def user_policy_key(target):
    return f"ai_free_limits:user:{target}"


def effective_user_policy(db, user_id):
    default = read_policy(db, user_policy_key("default"))
    override = read_policy(db, user_policy_key(user_id))
    if default is None:
        return override
    return {**default, **(override or {})}


def _policies(db, user_id, connection_id, model_id):
    user = effective_user_policy(db, user_id)
    budgets = (
        read_policy(db, "ai_free_limits:platform"),
        read_policy(db, f"ai_free_limits:connection:{connection_id}"),
        read_policy(db, f"ai_free_limits:model:{model_id}"),
    )
    if not user or any(not policy or policy.get("paused") for policy in (user, *budgets)):
        raise ApiError(409, 40925, "免费 AI 未配置完整或已暂停")
    return user, budgets


def _overrun(db, at, *filters):
    start = at.replace(hour=0, minute=0, second=0, microsecond=0)
    audit = AIPlatformAudit
    bill = AIPlatformStatementEntry
    entry = AIFreeReservation
    # The first successful match is audited once even if the call or original import was earlier.
    return (
        db.scalar(
            select(audit.id)
            .join(
                bill,
                bill.id == audit.changes["statement_entry_id"].as_integer(),
            )
            .join(entry, entry.run_id == bill.free_run_id)
            .where(
                audit.action == "supplier.statement",
                audit.created_at >= start,
                audit.created_at < start + timedelta(days=1),
                audit.changes["free_run_id"].as_string() == entry.run_id,
                bill.amount_minor > entry.cost_ceiling_minor,
                *filters,
            )
            .limit(1)
        )
        is not None
    )


def reserve(db, run, connection_id, at):
    # Shared configuration lock serializes the platform budget even across users and workers.
    lock_configuration(db)
    user, budgets = _policies(db, run.user_id, connection_id, run.model_id)
    currency = budgets[0]["currency"]
    ceiling = budgets[-1].get("max_request_minor")
    if not ceiling or any(row["currency"] != currency for row in budgets):
        raise ApiError(409, 40925, "免费 AI 需要同币种预算和已核对的单次成本上限")

    day = at.date().isoformat()
    if _overrun(db, at):
        raise ApiError(429, 42926, "免费 AI 账单已超过预留，今日调用暂停")
    entry = AIFreeReservation
    active = (entry.day == day, entry.state != "released")
    tokens = run.policy["input_max"] + run.policy["max_output"]
    requests, consumed = db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(func.coalesce(entry.actual_tokens, entry.token_ceiling)), 0),
        ).where(*active, entry.user_id == run.user_id)
    ).one()
    request_limit = user.get("daily_requests")
    if request_limit is not None and requests >= request_limit:
        raise ApiError(429, 42925, "免费 AI 今日调用额度不足")
    if consumed + tokens > user["daily_tokens"]:
        raise ApiError(429, 42925, "免费 AI 今日 Token 额度不足")

    bill = AIPlatformStatementEntry
    booked = func.coalesce(bill.amount_minor, entry.cost_ceiling_minor)
    total, connection_total, model_total, mismatches = db.execute(
        select(
            func.coalesce(func.sum(booked), 0),
            func.coalesce(
                func.sum(case((entry.connection_id == connection_id, booked), else_=0)), 0
            ),
            func.coalesce(func.sum(case((entry.model_id == run.model_id, booked), else_=0)), 0),
            func.count().filter(entry.currency != currency),
        )
        .outerjoin(bill, bill.free_run_id == entry.run_id)
        .where(*active)
    ).one()
    if mismatches or any(
        used + ceiling > policy["daily_minor"]
        for used, policy in zip((total, connection_total, model_total), budgets, strict=False)
    ):
        raise ApiError(429, 42926, "免费 AI 今日供应商预算不足")
    db.add(
        entry(
            run_id=run.id,
            day=day,
            user_id=run.user_id,
            connection_id=connection_id,
            model_id=run.model_id,
            currency=currency,
            token_ceiling=tokens,
            cost_ceiling_minor=ceiling,
            state="reserved",
        )
    )


def can_dispatch(db, run, at):
    lock_configuration(db)
    entry = db.get(AIFreeReservation, run.id)
    if entry is None or entry.day != at.date().isoformat():
        return False
    try:
        _, budgets = _policies(db, run.user_id, entry.connection_id, run.model_id)
    except ApiError:
        return False
    # The pending hold authorizes exactly one supplier-cost envelope. An edited
    # currency or per-call ceiling must be reserved anew, never converted here.
    if (
        any(policy["currency"] != entry.currency for policy in budgets)
        or budgets[-1].get("max_request_minor") != entry.cost_ceiling_minor
    ):
        return False
    return not _overrun(db, at)


def record_provider_reference(sessions, run_id, reference):
    # The provider worker may deliver its header after the user has already canceled.
    # Persist the trace without changing the run terminal state or wallet balance.
    with sessions.begin() as db:
        lock_configuration(db)
        entry = db.get(AIFreeReservation, run_id)
        if entry and entry.provider_request_id is None and entry.state != "released":
            entry.provider_request_id = reference


def finish(db, run):
    lock_configuration(db)
    entry = db.get(AIFreeReservation, run.id)
    if run.dispatched_at is None:
        entry.actual_tokens = 0
        entry.state = "released"
    else:
        inputs, outputs = run.input_tokens, run.output_tokens
        if (
            type(inputs) is int
            and type(outputs) is int
            and 0 <= inputs <= run.policy["input_max"]
            and 0 <= outputs <= run.policy["max_output"]
        ):
            entry.actual_tokens = inputs + outputs
        entry.state = "awaiting_statement"


def summary(db, scope, target, policy, at):
    day = at.date().isoformat()
    entry = AIFreeReservation
    bill = AIPlatformStatementEntry
    scope_filter = {
        "users": entry.user_id,
        "providers": entry.connection_id,
        "models": entry.model_id,
    }.get(scope)
    currency = policy.get("currency") if policy else None
    statement = (
        select(
            func.count().label("requests"),
            func.count().filter(entry.state != "released").label("active_requests"),
            func.coalesce(func.sum(entry.actual_tokens), 0).label("known_tokens"),
            func.coalesce(
                func.sum(entry.token_ceiling).filter(
                    entry.actual_tokens.is_(None),
                    entry.state != "released",
                ),
                0,
            ).label("held_tokens"),
            func.coalesce(
                func.sum(entry.cost_ceiling_minor).filter(
                    entry.state != "released", bill.id.is_(None)
                ),
                0,
            ).label("held_minor"),
            func.coalesce(func.sum(bill.amount_minor), 0).label("actual_minor"),
            func.count(bill.id).label("matched_statements"),
            func.count()
            .filter(entry.state == "awaiting_statement", bill.id.is_(None))
            .label("awaiting_statement"),
            func.count()
            .filter(entry.state != "released", entry.currency != currency)
            .label("currency_mismatches"),
        )
        .select_from(entry)
        .outerjoin(bill, bill.free_run_id == entry.run_id)
        .where(entry.day == day)
    )
    filters = (
        ()
        if scope_filter is None
        else (scope_filter == (int(target) if scope == "users" else target),)
    )
    row = db.execute(statement.where(*filters)).one()
    # The daily allowance clock resets, but outstanding supplier statements do not.
    # Aggregate only counts/day in the same scope, never mixed-currency totals or references.
    older = db.execute(
        select(func.count(), func.min(entry.day)).where(
            entry.day < day,
            entry.state == "awaiting_statement",
            ~select(bill.id).where(bill.free_run_id == entry.run_id).exists(),
            *filters,
        )
    ).one()
    comparable = currency is not None and not row.currency_mismatches
    return {
        "day": day,
        "requests": row.requests,
        "known_tokens": int(row.known_tokens),
        "active_requests": row.active_requests,
        "user_limits": policy if scope == "users" else None,
        "held_tokens": int(row.held_tokens),
        "awaiting_statement": row.awaiting_statement,
        "prior_days_unmatched": {"count": older[0], "oldest_utc_day": older[1]},
        "held_minor": int(row.held_minor) if comparable else None,
        "currency": currency,
        "matched_statement_minor": int(row.actual_minor)
        if comparable and row.matched_statements
        else None,
        "statement_exceeded": _overrun(db, at, *filters),
        "warning": (
            (row.held_minor + row.actual_minor) * 100
            >= policy["daily_minor"] * policy["warning_percent"]
        )
        if comparable
        else None,
    }
