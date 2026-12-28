"""跨进程持久化每日请求预算；失败尝试也占预算，避免失败重试绕过限额。

P5：limit 为 None 表示不限量（VIP 包月用户在有效期内），只计数不设上限。
超额提示由调用方传入 exhausted_message，须明确说明是哪档额度、如何开通，
且声明不会自动扣费；不静默扣费。
"""

from collections import defaultdict
from datetime import timedelta

from sqlalchemy import and_, case, func, select, update
from sqlalchemy.exc import IntegrityError

from ..errors import ApiError
from ..models.ai import (
    AIFreeReservation,
    AIPlatformAttempt,
    AIPlatformModel,
    AIPlatformStatementEntry,
    AIUsageDaily,
    AIWalletRun,
)
from ..serializers import iso
from ..time import utcnow
from .ai_model_governance import lock_configuration, record_change
from .ai_platform_connections import get_connection
from .ai_providers import _model_matches

PLATFORM_ATTEMPT_TIMEOUT = timedelta(minutes=2)


def day_key():
    return (utcnow() + timedelta(hours=8)).date().isoformat()


def _ensure_row(db, user_id, day):
    if not db.get(AIUsageDaily, (user_id, day)):
        try:
            with db.begin_nested():
                db.add(AIUsageDaily(user_id=user_id, day=day))
                db.flush()
        except IntegrityError:
            pass


def reserve(db, user_id, limit, exhausted_message=None):
    day = day_key()
    _ensure_row(db, user_id, day)
    if limit is None:
        # 不限量档：只计数，不设上限。
        db.execute(
            update(AIUsageDaily)
            .where(AIUsageDaily.user_id == user_id, AIUsageDaily.day == day)
            .values(requests=AIUsageDaily.requests + 1)
        )
        db.commit()
        return day
    changed = db.execute(
        update(AIUsageDaily)
        .where(
            AIUsageDaily.user_id == user_id,
            AIUsageDaily.day == day,
            AIUsageDaily.requests < limit,
        )
        .values(requests=AIUsageDaily.requests + 1)
    ).rowcount
    if changed != 1:
        db.rollback()
        raise ApiError(
            429,
            42901,
            exhausted_message or "今日 AI 请求额度已用完，次日北京时间零点重置",
        )
    db.commit()
    return day


def used_today(db, user_id):
    row = db.get(AIUsageDaily, (user_id, day_key()))
    return row.requests if row else 0


def finish(db, user_id, day, result=None):
    values = (
        {"failed": AIUsageDaily.failed + 1}
        if result is None
        else {
            "succeeded": AIUsageDaily.succeeded + 1,
            "prompt_tokens": AIUsageDaily.prompt_tokens
            + max(0, int(result.get("prompt_tokens") or 0)),
            "completion_tokens": AIUsageDaily.completion_tokens
            + max(0, int(result.get("completion_tokens") or 0)),
        }
    )
    db.execute(
        update(AIUsageDaily)
        .where(AIUsageDaily.user_id == user_id, AIUsageDaily.day == day)
        .values(**values)
    )
    db.commit()


def summary(db, user_id, limit):
    day = day_key()
    row = db.get(AIUsageDaily, (user_id, day))
    used = row.requests if row else 0
    return {
        "day": day,
        "timezone": "Asia/Shanghai",
        "daily_limit": limit,
        "remaining": None if limit is None else max(0, limit - used),
        **{
            key: getattr(row, key) if row else 0
            for key in (
                "requests",
                "succeeded",
                "failed",
                "prompt_tokens",
                "completion_tokens",
            )
        },
    }


def platform_probe_metrics(db, now):
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    attempt = AIPlatformAttempt
    statement = AIPlatformStatementEntry
    status = case(
        (
            and_(
                attempt.status == "dispatching",
                attempt.created_at <= now - PLATFORM_ATTEMPT_TIMEOUT,
            ),
            "unknown",
        ),
        else_=attempt.status,
    )
    currency = func.coalesce(statement.currency, attempt.currency)
    cost = func.coalesce(statement.amount_minor, attempt.cost_minor)
    cost_known = and_(cost.is_not(None), currency.is_not(None))
    rows = db.execute(
        select(
            status.label("status"),
            currency.label("currency"),
            func.count().label("requests"),
            func.count(attempt.latency_ms).label("latency_samples"),
            func.coalesce(func.sum(attempt.latency_ms), 0).label("latency_ms"),
            func.coalesce(func.sum(attempt.input_tokens), 0).label("inputs"),
            func.coalesce(func.sum(attempt.output_tokens), 0).label("outputs"),
            func.count()
            .filter(and_(attempt.input_tokens.is_not(None), attempt.output_tokens.is_not(None)))
            .label("usage_samples"),
            func.count().filter(cost_known).label("cost_samples"),
            func.coalesce(func.sum(case((cost_known, cost))), 0).label("cost_minor"),
        )
        .select_from(attempt)
        .outerjoin(statement, statement.attempt_id == attempt.id)
        .where(
            attempt.created_at >= start,
            attempt.created_at < end,
        )
        .group_by(status, currency)
    )

    by_status = defaultdict(int)
    actual_costs = defaultdict(int)
    terminal = latency_samples = latency_ms = 0
    inputs = outputs = usage_pending = cost_pending = 0
    for row in rows:
        by_status[row.status] += row.requests
        if row.status == "dispatching":
            continue
        terminal += row.requests
        latency_samples += row.latency_samples
        latency_ms += row.latency_ms
        inputs += row.inputs
        outputs += row.outputs
        usage_pending += row.requests - row.usage_samples
        cost_pending += row.requests - row.cost_samples
        if row.cost_samples:
            actual_costs[row.currency] += row.cost_minor

    return {
        "source": "admin_probes",
        "period_start": iso(start),
        "period_end": iso(end),
        "requests": sum(by_status.values()),
        "terminal_requests": terminal,
        "by_status": dict(by_status),
        "success_rate": by_status.get("succeeded", 0) / terminal if terminal else None,
        "average_latency_ms": latency_ms / latency_samples if latency_samples else None,
        "latency_samples": latency_samples,
        "input_tokens": inputs,
        "output_tokens": outputs,
        "usage_pending": usage_pending,
        "cost_pending": cost_pending,
        "actual_costs": [
            {"currency": code, "amount_minor": amount}
            for code, amount in sorted(actual_costs.items())
        ],
    }


def model_match_evidence(requested, served):
    # Missing either side is not evidence of an identity match. Never guess
    # aliases by normalizing punctuation or by consulting today's directory.
    if not requested or not served:
        return None
    return _model_matches(requested, served)


def platform_attempt_view(row, statement=None, requested_model=None):
    status = row.status
    error = row.error
    if status == "dispatching" and utcnow() - row.created_at >= PLATFORM_ATTEMPT_TIMEOUT:
        status, error = "unknown", "attempt_expired"
    return {
        "id": row.id,
        "model_id": row.model_id,
        "connection_id": row.connection_id,
        "actor_id": row.actor_id,
        "capability": row.capability,
        "status": status,
        "error": error,
        "usage_quality": row.usage_quality,
        "input_tokens": row.input_tokens,
        "output_tokens": row.output_tokens,
        "usage_details": row.usage_details,
        "provider_request_id": row.provider_request_id,
        "requested_model": requested_model,
        "served_model": row.served_model,
        "model_matches": model_match_evidence(requested_model, row.served_model),
        "latency_ms": row.latency_ms,
        "cost_minor": statement.amount_minor if statement else row.cost_minor,
        "estimated_cost_minor": row.estimated_cost_minor,
        "statement_entry_id": statement.id if statement else None,
        "reserved_cost_minor": row.reserved_cost_minor,
        "reserved_currency": row.reserved_currency,
        "currency": statement.currency if statement else row.currency,
        "created_at": iso(row.created_at),
    }


def record_provider_reference(sessions, run_id, reference):
    # The HTTP worker can receive a header after cancellation. Never reopen a run.
    with sessions.begin() as db:
        lock_configuration(db)
        entry = db.get(AIFreeReservation, run_id)
        if entry is not None:
            if entry.provider_request_id is None and entry.state != "released":
                entry.provider_request_id = reference
            return
        run = db.get(AIWalletRun, run_id)
        if (
            run
            and run.dispatched_at
            and not run.policy.get("free_ai")
            and run.provider_request_id is None
        ):
            run.provider_request_id = reference


def wallet_supplier_estimate(run):
    rates = run.policy.get("supplier_rates")
    if (
        not rates
        or run.state != "succeeded"
        or run.input_tokens is None
        or run.output_tokens is None
    ):
        return None
    return (
        run.input_tokens * rates["input_minor_per_million"]
        + run.output_tokens * rates["output_minor_per_million"]
        + 999_999
    ) // 1_000_000


def _matched_status(estimate, amount):
    if estimate is None:
        return "matched_no_estimate"
    return "matched" if estimate == amount else "amount_difference"


def statement_entry_view(row):
    return {
        "id": row.id,
        "connection_id": row.connection_id,
        "attempt_id": row.attempt_id,
        "free_run_id": row.free_run_id,
        "wallet_run_id": row.wallet_run_id,
        "statement_ref": row.statement_ref,
        "line_ref": row.line_ref,
        "provider_request_id": row.provider_request_id,
        "currency": row.currency,
        "amount_minor": row.amount_minor,
        "status": row.status,
        "created_at": iso(row.created_at),
    }


def record_statement_entry(db, actor_id, connection_id, body):
    lock_configuration(db)
    get_connection(db, connection_id, include_deleted=True)
    row = db.scalar(
        select(AIPlatformStatementEntry).where(
            AIPlatformStatementEntry.connection_id == connection_id,
            AIPlatformStatementEntry.statement_ref == body.statement_ref,
            AIPlatformStatementEntry.line_ref == body.line_ref,
        )
    )
    fields = body.model_dump()
    if row is not None and any(getattr(row, field) != value for field, value in fields.items()):
        raise ApiError(409, 40924, "该账单行已录入，金额或请求标识不同")
    if row is not None and any(
        value is not None for value in (row.attempt_id, row.free_run_id, row.wallet_run_id)
    ):
        db.commit()
        return statement_entry_view(row)

    before = row.status if row is not None else None
    if row is None:
        row = AIPlatformStatementEntry(
            connection_id=connection_id, actor_id=actor_id, status="unmatched", **fields
        )
        db.add(row)
    candidates = db.scalars(
        select(AIPlatformAttempt)
        .where(
            AIPlatformAttempt.connection_id == connection_id,
            AIPlatformAttempt.provider_request_id == body.provider_request_id,
        )
        .limit(2)
    ).all()
    free = db.scalars(
        select(AIFreeReservation)
        .where(
            AIFreeReservation.connection_id == connection_id,
            AIFreeReservation.provider_request_id == body.provider_request_id,
        )
        .limit(2)
    ).all()
    # The model's connection is immutable. A pre-send switch updates run.model_id
    # before dispatch, so this lookup covers only the channel that really sent.
    wallet = db.scalars(
        select(AIWalletRun)
        .join(AIPlatformModel, AIPlatformModel.id == AIWalletRun.model_id)
        .where(
            AIPlatformModel.connection_id == connection_id,
            AIWalletRun.provider_request_id == body.provider_request_id,
        )
        .limit(2)
    ).all()
    total = len(candidates) + len(free) + len(wallet)
    row.status = "unmatched" if total <= 1 else "ambiguous"
    if total == 1 and candidates:
        attempt = candidates[0]
        if attempt.status == "dispatching":
            row.status = "unmatched"
        elif attempt.reserved_currency != row.currency or (
            attempt.currency and attempt.currency != row.currency
        ):
            row.status = "currency_mismatch"
        elif (
            attempt.cost_minor is not None
            or db.scalar(
                select(AIPlatformStatementEntry.id).where(
                    AIPlatformStatementEntry.attempt_id == attempt.id,
                )
            )
            is not None
        ):
            row.status = "already_reconciled"
        else:
            row.attempt_id = attempt.id
            row.status = _matched_status(attempt.estimated_cost_minor, row.amount_minor)
    if total == 1 and free:
        reservation = free[0]
        if reservation.currency != row.currency:
            row.status = "currency_mismatch"
        elif reservation.state == "awaiting_statement":
            existing = db.scalar(
                select(AIPlatformStatementEntry.id).where(
                    AIPlatformStatementEntry.free_run_id == reservation.run_id,
                )
            )
            if existing is not None:
                row.status = "already_reconciled"
            else:
                row.free_run_id = reservation.run_id
                row.status = (
                    "ceiling_exceeded"
                    if row.amount_minor > reservation.cost_ceiling_minor
                    else "matched_no_estimate"
                )
    if total == 1 and wallet:
        run = wallet[0]
        rates = run.policy.get("supplier_rates")
        currency = (run.policy.get("supplier_budget") or {}).get("currency") or (rates or {}).get(
            "currency"
        )
        if run.state == "reserved" or not run.dispatched_at or run.policy.get("free_ai"):
            row.status = "unmatched"
        elif not currency:
            row.status = "currency_unverified"
        elif currency != row.currency:
            row.status = "currency_mismatch"
        elif (
            db.scalar(
                select(AIPlatformStatementEntry.id).where(
                    AIPlatformStatementEntry.wallet_run_id == run.id
                )
            )
            is not None
        ):
            row.status = "already_reconciled"
        else:
            row.wallet_run_id = run.id
            ceiling = (run.policy.get("supplier_budget") or {}).get("ceiling_minor")
            row.status = (
                "ceiling_exceeded"
                if ceiling is not None and row.amount_minor > ceiling
                else _matched_status(wallet_supplier_estimate(run), row.amount_minor)
            )
    db.flush()
    if before != row.status:
        record_change(
            db,
            actor_id,
            "supplier.statement",
            connection_id,
            {
                "before": before,
                "after": row.status,
                "statement_entry_id": row.id,
                "attempt_id": row.attempt_id,
                "free_run_id": row.free_run_id,
                "wallet_run_id": row.wallet_run_id,
            },
        )
    db.commit()
    return statement_entry_view(row)
