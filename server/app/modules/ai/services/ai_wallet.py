"""Durable quota reservations for isolated text runs."""

import hashlib
import json
from collections import Counter, defaultdict
from datetime import timedelta
from itertools import groupby
from uuid import uuid4

from sqlalchemy import case, delete, func, select

from app.config import DEFAULT_AI_GENERATION_TIMEOUT
from app.database import begin_development_transaction
from app.errors import ApiError
from app.models import AIConversation, AIMessage, CommerceOrder, CommerceRefund, User
from app.models.ai import (
    AIFreeReservation,
    AIPlatformConnection,
    AIPlatformModel,
    AIPlatformStatementEntry,
    AIWalletBucket,
    AIWalletEvent,
    AIWalletQuote,
    AIWalletRun,
)
from app.modules.study.services.exam import reject_during_exam
from app.serializers import iso
from app.time import utcnow

from . import (
    ai_free_budget,
    ai_history,
    ai_model_governance,
    ai_platform_connections,
    ai_routing,
    ai_supplier_budget,
    ai_traffic,
    ai_usage,
)
from .ai import SCENES
from .ai_output_limits import DEFAULT_OUTPUT_TOKENS, model_output_limit

# Default credit policy when a model has no published price.
POLICY = {
    "version": "isolated-text-v1",
    "input_units": 1,
    "output_units": 1,
    "max_output": DEFAULT_OUTPUT_TOKENS,
}
QUOTE_LIFETIME = timedelta(minutes=2)
TERMINAL_REASONS = {
    "provider_model_mismatch": "上游返回了其他模型，已停止交付且未扣费",
    "channel_limit": "该渠道正在冷却或限流，本次未发送，请稍后再试",
    "provider_failed": "AI 服务异常，请稍后重试",
    "provider_timeout": "模型服务响应超时，本次未扣额度",
    "provider_rate_limited": "模型服务商正在限流，请稍后再试，本次未扣额度",
    "provider_access_denied": "模型服务商拒绝了此渠道的访问，请联系管理员检查凭据和模型授权",
    "provider_not_found": "模型服务商未找到这个模型或接口，请检查模型目录或选择其他模型",
    "provider_unavailable": "模型服务商暂时无法响应，请稍后再试或选择其他模型",
    "provider_input_limit": "输入超过当前模型的上下文容量，请缩短本轮内容或选择上下文更大的模型",
    "provider_output_limit": "模型在生成正文前已用完本轮输出额度，请缩短任务或选择输出额度更高的模型",
    "provider_incomplete": "模型服务未完整返回，本次未扣额度",
    "usage_unverified": "无法核实模型用量，本次未扣额度",
    "canceled": "用户已停止生成",
    "interrupted": "生成连接已中断",
    "expired": "生成超时，已释放预占额度",
}


def lock_wallet(db, user_id):
    begin_development_transaction(db)
    if db.scalar(select(User.id).where(User.id == user_id).with_for_update()) is None:
        raise ApiError(404, 40401, "用户不存在")


def _event(db, bucket, actor, kind, available, reserved, run_id=None):
    db.add(
        AIWalletEvent(
            bucket_id=bucket.id,
            run_id=run_id,
            actor_id=actor,
            kind=kind,
            available_delta=available,
            reserved_delta=reserved,
        )
    )


def grant(db, user_id, admin_id, key, units, expires_at, *, scope="general"):
    bucket_id = stage_grant(db, user_id, admin_id, key, units, expires_at, scope=scope)
    db.commit()
    return bucket_id


def stage_grant(db, user_id, admin_id, key, units, expires_at, *, scope="general"):
    lock_wallet(db, user_id)
    bucket = db.scalar(
        select(AIWalletBucket).where(
            AIWalletBucket.user_id == user_id,
            AIWalletBucket.grant_key == key,
        )
    )
    if bucket is not None:
        totals = db.execute(
            select(*_ledger_columns(bucket.id)).where(AIWalletEvent.bucket_id == bucket.id)
        ).one()
        if not _consistent(bucket, totals) or bucket.id in _allocation_drift(
            db, AIWalletRun.user_id == user_id
        ):
            raise ApiError(409, 40922, "原赠额或余额流水不一致，请先核对")
        if totals.granted != units or bucket.expires_at != expires_at or bucket.scope != scope:
            raise ApiError(409, 40922, "额度发放键已用于另一笔操作")
    else:
        if expires_at is None or expires_at <= utcnow():
            raise ApiError(400, 40022, "额度桶必须在未来到期")
        bucket = AIWalletBucket(
            user_id=user_id,
            grant_key=key,
            scope=scope,
            available=units,
            reserved=0,
            expires_at=expires_at,
        )
        db.add(bucket)
        db.flush()
        _event(db, bucket, admin_id, "grant", units, 0)
    return bucket.id


def refund_pending(*, require_hold=False):
    """Keep the purchased bucket intact while a provider is processing its refund."""
    query = (
        select(CommerceRefund.id)
        .join(CommerceOrder, CommerceOrder.id == CommerceRefund.order_id)
        .where(
            CommerceRefund.status == "processing",
            CommerceRefund.user_id == AIWalletBucket.user_id,
            CommerceOrder.user_id == AIWalletBucket.user_id,
            AIWalletBucket.grant_key == "commerce:" + CommerceOrder.order_no,
        )
    )
    # A fresh query after a failure can block spending pending a response.
    # Only a continuous, pre-expiry hold can block the expiry sweep.
    if require_hold:
        query = query.where(CommerceRefund.held_units > 0)
    return query.exists()


def balance(db, user_id):
    now = utcnow()
    rows = db.execute(
        select(AIWalletBucket, refund_pending())
        .execution_options(populate_existing=True)
        .where(
            AIWalletBucket.user_id == user_id,
            AIWalletBucket.scope == "general",
        )
    ).all()
    spendable = [row for row, held in rows if not held and row.available and row.valid_at(now)]
    deadline = min((row.expires_at for row in spendable if row.expires_at), default=None)
    return {
        "available": sum(row.available for row in spendable),
        "next_expiry": {
            "expires_at": iso(deadline),
            "available": sum(row.available for row in spendable if row.expires_at == deadline),
        }
        if deadline
        else None,
        "refund_pending": sum(row.available for row, held in rows if held),
        "reserved": sum(row.reserved for row, _ in rows),
        "policy_version": POLICY["version"],
    }


def _reserve(db, user_id, run_id, maximum, at):
    if maximum == 0:
        return []
    rows = db.scalars(
        select(AIWalletBucket)
        .execution_options(populate_existing=True)
        .where(
            AIWalletBucket.user_id == user_id,
            AIWalletBucket.scope == "general",
            AIWalletBucket.valid_at(at),
            AIWalletBucket.available > 0,
            ~refund_pending(),
        )
        .order_by(AIWalletBucket.expires_at.asc().nulls_last(), AIWalletBucket.id),
    ).all()
    if sum(row.available for row in rows) < maximum:
        raise ApiError(402, 40220, "测试额度不足")
    remaining, allocation = maximum, []
    for bucket in rows:
        amount = min(bucket.available, remaining)
        bucket.available -= amount
        bucket.reserved += amount
        _event(db, bucket, user_id, "reserve", -amount, amount, run_id)
        allocation.append({"bucket_id": bucket.id, "units": amount})
        remaining -= amount
        if not remaining:
            break
    return allocation


def _allocation_errors(rows):
    # 不能仅比较净额。用保存的分配顺序、实扣和结算时点重建逐桶应有流水。
    first = rows[0]
    actual = defaultdict(Counter)
    expiry = {}
    for row in rows:
        if row.bucket_id is not None:
            actual[row.bucket_id][row.kind, row.available_delta, row.reserved_delta] += 1
            expiry[row.bucket_id] = row.expires_at

    expected = {}
    referenced = set()
    remaining = first.debited
    allocated = 0
    pending = first.state == "reserved"
    invalid = (
        not isinstance(first.allocation, list)
        or pending != (first.finished_at is None)
        or remaining < 0
        or (first.state != "succeeded" and remaining != 0)
    )
    for part in first.allocation if isinstance(first.allocation, list) else ():
        if not isinstance(part, dict):
            invalid = True
            continue
        key, units = part.get("bucket_id"), part.get("units")
        # 即使数量损坏或整笔流水丢失，仍需标记原分配能定位到的桶。
        if type(key) is int:
            referenced.add(key)
        if type(key) is not int or key in expected or type(units) is not int or units <= 0:
            invalid = True
            continue
        allocated += units
        events = expected[key] = Counter([("reserve", -units, units)])
        if pending:
            continue
        debit = min(remaining, units)
        if debit:
            events["settle", 0, -debit] += 1
            remaining -= debit
        refund = units - debit
        if refund and first.finished_at and key in expiry:
            if expiry[key] is None or expiry[key] > first.finished_at:
                events["release", refund, -refund] += 1
            else:
                events["expire", 0, -refund] += 1

    keys = referenced | actual.keys()
    if invalid or remaining or allocated != first.quoted_max:
        return keys | {None}  # 无法定位桶时，运行本身仍须报错。
    return {key for key in keys if expected.get(key) != actual.get(key)}


def _allocation_drift(db, condition):
    # 以运行而非流水为起点，才能发现整笔缺失。按账号或单次运行流式读取，避免每桶单独查询。
    run, event, bucket = AIWalletRun, AIWalletEvent, AIWalletBucket
    query = (
        select(
            run.id,
            run.allocation,
            run.quoted_max,
            run.debited,
            run.state,
            run.finished_at,
            event.bucket_id,
            event.kind,
            event.available_delta,
            event.reserved_delta,
            bucket.expires_at,
        )
        .select_from(run)
        .outerjoin(event, event.run_id == run.id)
        .outerjoin(bucket, bucket.id == event.bucket_id)
        .where(condition)
        .order_by(run.id)
        .execution_options(yield_per=256)
    )
    errors = set()
    for _, rows in groupby(db.execute(query), key=lambda row: row.id):
        errors.update(_allocation_errors(list(rows)))
    return errors


def _invalid_reservations(condition):
    # 同一笔预占只能由同一运行在原桶内结清。按桶或按运行单独求和均可能掩盖错退。
    event, run, bucket = AIWalletEvent, AIWalletRun, AIWalletBucket
    available, reserved = event.available_delta, event.reserved_delta
    reserve = (event.kind == "reserve") & (reserved > 0) & (available == -reserved)
    release = (event.kind == "release") & (available == -reserved)
    settle = (event.kind == "settle") & (run.state == "succeeded") & (available == 0)
    expire = (event.kind == "expire") & (available == 0)
    closing = (run.state != "reserved") & (reserved < 0) & (release | settle | expire)
    valid = (
        (event.actor_id == bucket.user_id) & (run.user_id == bucket.user_id) & (reserve | closing)
    )
    # 订单与活动由受益人入账，独立赠额与人工退款由管理员经办。历史经办权限
    # 无法再核实时标记待核，不凭对平的净额重发，也不自动调整余额。
    owner = event.actor_id == bucket.user_id
    # 同号管理员重建后，不能拿今天的角色为其建号前的历史经办背书。
    operator = (
        select(User.id)
        .where(User.id == event.actor_id, User.role == "admin", User.created_at <= event.created_at)
        .correlate(event)
        .exists()
    )
    online = func.substr(bucket.grant_key, 1, 9) == "commerce:"
    manual = func.substr(bucket.grant_key, 1, 7) == "manual:"
    marketing = (func.substr(bucket.grant_key, 1, 9) == "campaign:") | (
        func.substr(bucket.grant_key, 1, 7) == "coupon:"
    )
    grant = (event.kind == "grant") & case((online | manual | marketing, owner), else_=operator)
    refund = (event.kind == "refund") & ((online & owner) | (manual & operator))
    expired = (
        (event.kind == "expire")
        & owner
        & bucket.expires_at.is_not(None)
        & (event.created_at >= bucket.expires_at)
    )
    standalone = (
        event.run_id.is_(None) & (reserved == 0) & (grant | ((refund | expired) & (available < 0)))
    )
    return (
        select(event.bucket_id)
        .join(bucket, bucket.id == event.bucket_id)
        .outerjoin(run, run.id == event.run_id)
        .where(condition, ~standalone)
        .group_by(event.bucket_id, event.run_id, run.state)
        .having(
            (func.count(case((valid, 1))) != func.count())
            | ((run.state != "reserved") & (func.sum(reserved) != 0))
        )
        .correlate_except(event, bucket, run)
        .exists()
    )


def _ledger_columns(bucket_id):
    event = AIWalletEvent
    grant = event.kind == "grant"
    original = (
        grant & (event.available_delta > 0) & (event.reserved_delta == 0) & event.run_id.is_(None)
    )
    return (
        _invalid_reservations(event.bucket_id == bucket_id).label("invalid_reservations"),
        func.count(case((grant, 1))).label("grant_count"),
        func.max(case((original, event.available_delta))).label("granted"),
        func.coalesce(func.sum(event.available_delta), 0).label("ledger_available"),
        func.coalesce(func.sum(event.reserved_delta), 0).label("ledger_reserved"),
    )


def _consistent(bucket, totals):
    # 余额相等也不能替代唯一、可归属的原始发放流水。缺证不补造，不重新发放。
    return (
        not totals.invalid_reservations
        and totals.grant_count == 1
        and totals.granted is not None
        and bucket.available == totals.ledger_available
        and bucket.reserved == totals.ledger_reserved
    )


def reconcile_buckets(db, user_id, after_id, limit):
    # Read snapshots and event totals in one statement so concurrent settlement cannot cause false drift.
    page = (
        select(
            AIWalletBucket.id,
            AIWalletBucket.scope,
            AIWalletBucket.expires_at,
            AIWalletBucket.available,
            AIWalletBucket.reserved,
        )
        .where(
            AIWalletBucket.user_id == user_id,
            AIWalletBucket.id > after_id,
        )
        .order_by(AIWalletBucket.id)
        .limit(limit + 1)
        .cte()
    )
    rows = db.execute(
        select(
            page.c.id,
            page.c.scope,
            page.c.expires_at,
            page.c.available,
            page.c.reserved,
            *_ledger_columns(page.c.id),
        )
        .outerjoin(AIWalletEvent, AIWalletEvent.bucket_id == page.c.id)
        .group_by(
            page.c.id,
            page.c.scope,
            page.c.expires_at,
            page.c.available,
            page.c.reserved,
        )
        .order_by(page.c.id)
    ).all()
    errors = _allocation_drift(db, AIWalletRun.user_id == user_id) if rows else set()
    at = utcnow()
    items = [
        {
            "bucket_id": row.id,
            "scope": row.scope,
            "expires_at": iso(row.expires_at),
            "expired": row.expires_at is not None and row.expires_at <= at,
            "available": row.available,
            "reserved": row.reserved,
            "ledger_available": int(row.ledger_available),
            "ledger_reserved": int(row.ledger_reserved),
            "consistent": _consistent(row, row) and row.id not in errors,
        }
        for row in rows[:limit]
    ]
    return {"items": items, "next_after_id": items[-1]["bucket_id"] if len(rows) > limit else None}


def reconcile_run(db, run_id):
    event = AIWalletEvent
    totals = (
        select(
            event.run_id,
            func.sum(case((event.kind == "reserve", event.reserved_delta), else_=0)).label("held"),
            func.sum(case((event.kind == "settle", -event.reserved_delta), else_=0)).label(
                "debited"
            ),
            func.sum(case((event.kind == "release", event.available_delta), else_=0)).label(
                "released"
            ),
            func.sum(case((event.kind == "expire", -event.reserved_delta), else_=0)).label(
                "expired"
            ),
            func.sum(event.reserved_delta).label("outstanding"),
            func.sum(event.available_delta).label("available_change"),
        )
        .where(event.run_id == run_id)
        .group_by(event.run_id)
        .subquery()
    )
    row = db.execute(
        select(
            AIWalletRun,
            totals.c.held,
            totals.c.debited,
            totals.c.outstanding,
            totals.c.released,
            totals.c.expired,
            totals.c.available_change,
            _invalid_reservations(event.run_id == run_id),
            AIFreeReservation,
            AIPlatformStatementEntry,
        )
        .outerjoin(
            totals,
            totals.c.run_id == AIWalletRun.id,
        )
        .outerjoin(AIFreeReservation, AIFreeReservation.run_id == AIWalletRun.id)
        .outerjoin(
            AIPlatformStatementEntry,
            (AIPlatformStatementEntry.free_run_id == AIFreeReservation.run_id)
            | (AIPlatformStatementEntry.wallet_run_id == AIWalletRun.id),
        )
        .where(AIWalletRun.id == run_id)
        .execution_options(populate_existing=True)
    ).one_or_none()
    if row is None:
        raise ApiError(404, 40401, "生成记录不存在")
    (
        run,
        held,
        debited,
        outstanding,
        released,
        expired,
        available_change,
        invalid,
        reservation,
        statement,
    ) = row
    expected_outstanding = run.quoted_max if run.state == "reserved" else 0
    rates = run.policy.get("supplier_rates")
    estimate = ai_usage.wallet_supplier_estimate(run)
    requested = run.policy.get("provider_model_id")
    return {
        **receipt(run),
        "requested_model": requested,
        "model_matches": False
        if run.reason == "provider_model_mismatch"
        else ai_usage.model_match_evidence(requested, run.served_model),
        "supplier_statement_status": statement.status if statement else None,
        "estimated_supplier_cost_minor": estimate,
        "estimated_supplier_currency": rates["currency"] if estimate is not None else None,
        "user_id": run.user_id,
        "model_id": run.model_id,
        "provider_usage_quality": (
            "exact"
            if run.state == "succeeded"
            else "unknown"
            if run.dispatched_at
            else "not_dispatched"
        ),
        "supplier_cost_minor": statement.amount_minor if statement else None,
        "provider_request_id": reservation.provider_request_id
        if reservation
        else run.provider_request_id,
        "supplier_statement_id": statement.id if statement else None,
        "supplier_currency": reservation.currency
        if reservation
        else (
            statement.currency
            if statement
            else (run.policy.get("supplier_budget") or {}).get("currency")
            or (rates or {}).get("currency")
        ),
        "supplier_budget": run.policy.get("supplier_budget"),
        "ledger_held_units": int(held or 0),
        "ledger_debited_units": int(debited or 0),
        "ledger_outstanding_units": int(outstanding or 0),
        "ledger_released_units": int(released or 0),
        "ledger_expired_units": int(expired or 0),
        "consistent": not invalid
        and not _allocation_drift(db, AIWalletRun.id == run_id)
        and (held or 0) == run.quoted_max
        and (debited or 0) == run.debited
        and (outstanding or 0) == expected_outstanding
        and (available_change or 0) == (released or 0) - run.quoted_max
        and (released or 0) + (expired or 0) == run.quoted_max - run.debited - expected_outstanding,
    }


def _trace(run, reason=None):
    return json.dumps(
        {
            "run_id": run.id,
            "state": "waiting_first_token" if run.state == "reserved" else run.state,
            "reason": TERMINAL_REASONS.get(reason),
            "interrupted": run.state in {"failed", "interrupted", "canceled"},
            "aborted": run.state == "canceled",
            "failed": run.state == "failed",
            "truncated": reason == "output_limit",
            **({"served_model": run.served_model} if run.served_model else {}),
        },
        ensure_ascii=False,
    )


def _validate_text(body):
    if not body.content or not body.content.strip():
        raise ApiError(400, 40022, "请输入消息")
    if body.image_keys or body.use_tools or body.use_search or body.use_learning_records:
        raise ApiError(400, 40022, "当前模型通道仅支持文本对话")


def _request_hash(body):
    return hashlib.sha256(
        body.model_dump_json(exclude={"request_id", "quote_id"}).encode()
    ).hexdigest()


def _context_hash(messages):
    return hashlib.sha256(json.dumps(messages, ensure_ascii=False).encode()).hexdigest()


def _prepare_context(db, user_id, body, at, *, coverage=None):
    convo, history = None, []
    if body.conversation_id is not None:
        convo = db.get(AIConversation, body.conversation_id, populate_existing=True)
        if convo is None or convo.user_id != user_id:
            raise ApiError(404, 40401, "对话不存在")
        if convo.busy_until and convo.busy_until > at:
            raise ApiError(409, 40901, "该对话仍在生成回答")
        history = list(
            db.scalars(
                ai_history.conversation_messages(convo.id)
                .execution_options(populate_existing=True)
                .order_by(AIMessage.id.desc())
                .limit(ai_history.HISTORY_SCAN_ROWS + 1)
            )
        )
    messages = [{"role": "user", "content": body.content}]
    size = len(body.content.encode()) + 128
    instruction = SCENES[body.scene] if body.scene != "general" else None
    if instruction:
        size += len(instruction.encode()) + 64
    # The full current message and scene instruction are never silently shortened.
    # The configurable history budget governs only which prior pairs fit.
    pairs, history_size, observed = ai_history.project_complete_turns(
        history[: ai_history.HISTORY_SCAN_ROWS],
        byte_budget=max(0, db.info["settings"].ai_history_budget_bytes - size),
        more_rows=len(history) > ai_history.HISTORY_SCAN_ROWS,
    )
    messages[:0] = [{"role": item.role, "content": item.content} for pair in pairs for item in pair]
    if instruction:
        messages.insert(0, {"role": "system", "content": instruction})
    if coverage is not None:
        coverage.update(observed)
    return convo, messages, size + history_size


def _policy_for_model(model, input_max, free=False):
    output_max = model_output_limit(model)
    if free:
        return {
            **POLICY,
            "version": "isolated-free-text-v1",
            "input_units": 0,
            "output_units": 0,
            "input_max": input_max,
            "max_output": output_max,
            "free_ai": True,
        }
    published = (model.user_credit_pricing or {}).get("published")
    if published is None:
        # Existing isolated fixture traffic can continue without a configured model price.
        return {**POLICY, "input_max": input_max}
    return {**published, "input_max": input_max, "max_output": output_max}


def _credit_cost(policy, inputs, outputs):
    if "input_units_per_million" in policy:
        numerator = (
            inputs * policy["input_units_per_million"]
            + outputs * policy["output_units_per_million"]
        )
        return (numerator + 999_999) // 1_000_000
    return inputs * policy["input_units"] + outputs * policy["output_units"]


def _maximum(policy):
    return _credit_cost(policy, policy["input_max"], policy["max_output"])


def _admission_time(db):
    # The caller holds the user lock. Waiting for configuration can cross a
    # quote deadline, the queue lease, a traffic minute or a UTC budget day.
    ai_model_governance.lock_configuration(db)
    return utcnow()


def create_quote(db, user_id, body):
    _validate_text(body)
    lock_wallet(db, user_id)
    reject_during_exam(db, user_id)
    at = _admission_time(db)
    model, route = ai_routing.select_model_locked(db, user_id, body.model_id, at)
    coverage = {}
    _, messages, size = _prepare_context(db, user_id, body, at, coverage=coverage)
    policy = _policy_for_model(model, size, db.info["settings"].ai_isolated_free_enabled)
    policy.update(route)
    quote = AIWalletQuote(
        id=str(uuid4()),
        user_id=user_id,
        model_id=model.id,
        request_hash=_request_hash(body),
        context_hash=_context_hash(messages),
        policy=policy,
        units=_maximum(policy),
        expires_at=at + QUOTE_LIFETIME,
    )
    available = balance(db, user_id)["available"]
    db.add(quote)
    db.commit()
    return {
        "quote_id": quote.id,
        "model_id": model.id,
        **ai_routing.view(model.id, policy),
        "expires_at": quote.expires_at.isoformat() + "Z",
        "history_coverage": coverage,
        "max_output_tokens": quote.policy["max_output"],
        "maximum_units": quote.units,
        "available_units": available,
        "policy_version": policy["version"],
    }


def begin_run(db, user, body, request_key, quote_id=None):
    _validate_text(body)
    lock_wallet(db, user.id)
    reject_during_exam(db, user.id)
    fingerprint = _request_hash(body)
    previous = db.scalar(
        select(AIWalletRun)
        .execution_options(populate_existing=True)
        .where(
            AIWalletRun.user_id == user.id,
            AIWalletRun.request_key == request_key,
        )
    )
    if previous is not None:
        if previous.request_hash != fingerprint or (
            quote_id and quote_id != previous.policy.get("quote_id")
        ):
            raise ApiError(409, 40922, "请求键已用于另一条消息或报价")
        if previous.state == "reserved":
            raise ApiError(409, 40922, "该请求正在处理，请勿重复提交")
        db.commit()
        return previous, None, None

    at = _admission_time(db)
    model, route = ai_routing.select_model_locked(db, user.id, body.model_id, at)
    convo, messages, size = _prepare_context(db, user.id, body, at)
    free = db.info["settings"].ai_isolated_free_enabled
    quote = db.get(AIWalletQuote, quote_id, populate_existing=True) if quote_id else None
    if quote_id:
        if quote is None or quote.user_id != user.id:
            raise ApiError(404, 40421, "报价不存在")
        if (
            quote.run_id is not None
            or quote.expires_at <= at
            or quote.model_id != model.id
            or bool(quote.policy.get("free_ai")) != free
            or quote.request_hash != fingerprint
            or quote.context_hash != _context_hash(messages)
        ):
            raise ApiError(409, 40923, "报价已失效，请重新获取报价")
    connection = ai_platform_connections.get_connection(db, model.connection_id)
    provider = ai_platform_connections.open_provider(connection, db.info["settings"])
    provider.require_model_match = True
    if convo is None:
        convo = AIConversation(user_id=user.id, scene=body.scene, title=body.content[:20])
        db.add(convo)
        db.flush()
    # A fresh catalog may remove a quoted fallback, but it cannot add or replace one.
    policy = (
        {**quote.policy, "quote_id": quote.id}
        if quote
        else {**_policy_for_model(model, size, free), **route}
    )
    policy["supplier_rates"] = model.supplier_rates
    # Pin the provider configuration across reservation/dispatch for every new
    # request; changing a compatibility profile or rotating a key invalidates
    # any not-yet-dispatched run without exposing the captured credential.
    policy.update(
        provider_model_id=model.provider_model_id,
        provider_model_revision=model.revision,
        provider_connection_revision=connection.revision,
    )
    # Only a model explicitly declared and probed by an administrator may emit
    # provisional upstream text. Free mode keeps its full cost/token hold on
    # ambiguous cancellation; paid mode retains settlement-before-delivery.
    if free and "stream_text" in model.verified_capabilities:
        policy.update(
            native_stream=True,
            stream_model_revision=model.revision,
            stream_connection_revision=connection.revision,
        )
    run = AIWalletRun(
        id=str(uuid4()),
        user_id=user.id,
        model_id=model.id,
        request_key=request_key,
        request_hash=fingerprint,
        state="reserved",
        policy=policy,
        allocation=[],
        quoted_max=quote.units if quote else _maximum(policy),
        expires_at=at + timedelta(seconds=60),
    )
    db.add(run)
    db.flush()
    ai_routing.audit(db, run)
    if free:
        ai_free_budget.reserve(db, run, model.connection_id, at)
    else:
        ai_supplier_budget.reserve(db, run, model.connection_id, at)
        run.allocation = _reserve(db, user.id, run.id, run.quoted_max, at)
    if quote:
        quote.run_id = run.id
    convo.scene = body.scene
    convo.request_token = run.id
    convo.busy_until = run.expires_at
    convo.updated_at = at
    db.add(AIMessage(conversation_id=convo.id, role="user", content=body.content))
    db.flush()
    reply = AIMessage(
        conversation_id=convo.id, role="assistant", content="", tool_trace=_trace(run)
    )
    db.add(reply)
    db.flush()
    run.message_id = reply.id
    db.commit()
    return run, provider, (model.provider_model_id, messages)


def _run_context(db, run):
    # Dispatch and settlement must check the current conversation owner.
    if not run.message_id:
        return None, None
    message = db.get(AIMessage, run.message_id, populate_existing=True)
    if not message:
        return None, None
    return message, db.get(AIConversation, message.conversation_id, populate_existing=True)


def claim_dispatch(db, user_id, run_id, *, generation_timeout=DEFAULT_AI_GENERATION_TIMEOUT):
    lock_wallet(db, user_id)
    run = db.get(AIWalletRun, run_id, populate_existing=True)
    if (
        not run
        or run.user_id != user_id
        or run.state != "reserved"
        or run.dispatched_at is not None
    ):
        db.commit()
        return None
    at = _admission_time(db)
    budget = ai_free_budget if run.policy.get("free_ai") else ai_supplier_budget
    if run.expires_at <= at or not budget.can_dispatch_locked(db, run, at):
        db.commit()
        return None
    if run.policy.get("native_stream") or "provider_connection_revision" in run.policy:
        model = db.get(AIPlatformModel, run.model_id, populate_existing=True)
        connection = (
            db.get(AIPlatformConnection, model.connection_id, populate_existing=True)
            if model
            else None
        )
        # Capability or key rotation between reservation and dispatch invalidates
        # the captured provider. Do not fall back with stale credentials.
        if (
            model is None
            or model.status != "published"
            or (
                run.policy.get("native_stream") and "stream_text" not in model.verified_capabilities
            )
            or model.revision
            != run.policy.get("provider_model_revision", run.policy.get("stream_model_revision"))
            or connection is None
            or not connection.enabled
            or connection.revision
            != run.policy.get(
                "provider_connection_revision", run.policy.get("stream_connection_revision")
            )
        ):
            db.commit()
            return None
        try:
            ai_routing.require_text_access(db, user_id, run.model_id)
        except ApiError:
            db.commit()
            return None
    _, convo = _run_context(db, run)
    if convo is None or convo.request_token != run.id:
        db.commit()
        return None
    if "provider_connection_revision" in run.policy or run.policy.get("native_stream"):
        epoch = ai_traffic.admit(connection, at, generation_timeout)
        if epoch:
            run.policy = {**run.policy, "traffic_epoch": epoch}
    # The short queue lease ends here. The conversation and its reservation stay
    # together through the upstream deadline and final settlement.
    run.expires_at = at + timedelta(seconds=generation_timeout + 30)
    convo.busy_until = run.expires_at
    run.dispatched_at = at
    db.commit()
    return run


def switch_before_send(db, settings, user_id, run_id):
    """Only the dispatch owner may call this after a transport-proven pre-send failure."""
    lock_wallet(db, user_id)
    routing = ai_model_governance.lock_configuration(db)
    run = db.get(AIWalletRun, run_id, populate_existing=True)
    at = utcnow()
    if (
        not run
        or run.user_id != user_id
        or run.state != "reserved"
        or run.dispatched_at is None
        or run.expires_at <= at
    ):
        return None
    policy = run.policy
    backup_id = policy.get("backup_id")
    if (
        not policy.get("automatic")
        or not backup_id
        or policy.get("route_reason")
        or routing.default_model_id != run.model_id
        or routing.fallback_model_id != backup_id
        or run.model_id == backup_id
    ):
        return None
    _, convo = _run_context(db, run)
    if convo is None or convo.request_token != run.id:
        return None
    ai_routing.require_text_access(db, user_id, run.model_id, backup_id)
    original = db.get(AIPlatformModel, run.model_id)
    model = db.get(AIPlatformModel, backup_id)
    source = ai_platform_connections.get_connection(db, original.connection_id)
    target = ai_platform_connections.get_connection(db, model.connection_id)
    if (
        source.id == target.id
        or target.revision != policy.get("backup_connection_revision")
        or model.revision != policy.get("backup_model_revision")
        or source.revision != policy["provider_connection_revision"]
        or original.revision != policy["provider_model_revision"]
        or (policy.get("native_stream") and "stream_text" not in model.verified_capabilities)
    ):
        return None
    replacement = _policy_for_model(model, policy["input_max"], policy.get("free_ai", False))
    if not ai_routing.priced_like(policy, replacement):
        return None
    provider = ai_platform_connections.open_provider(target, settings)
    provider.require_model_match = True
    run.model_id = model.id
    if policy.get("free_ai"):
        ai_free_budget.reserve(db, run, target.id, at, replace_unsent=True)
    else:
        run.policy = {**run.policy, "supplier_rates": model.supplier_rates}
        ai_supplier_budget.reserve(db, run, target.id, at, replace_unsent=True)
    epoch = ai_traffic.admit(target, at, settings.ai_generation_timeout_seconds)
    ai_traffic.observe(db, source, policy.get("traffic_epoch"), "provider_unavailable", user_id, at)
    run.policy = {
        **run.policy,
        "model_name": model.name,
        "route_reason": "connect_failed",
        "provider_model_id": model.provider_model_id,
        "provider_model_revision": model.revision,
        "provider_connection_revision": target.revision,
        "supplier_rates": model.supplier_rates,
        "traffic_epoch": epoch,
    }
    ai_routing.audit(db, run)
    db.commit()
    return provider, model.provider_model_id


def _confirmed_unsent(db, run, model_id):
    """Called under wallet and configuration locks for the actual dispatch target."""
    if (
        not run.dispatched_at
        or run.model_id != model_id
        or run.state not in {"reserved", "canceled", "interrupted"}
        or run.provider_request_id
        or run.input_tokens is not None
        or run.output_tokens is not None
    ):
        return False
    if run.policy.get("free_ai"):
        entry = db.get(AIFreeReservation, run.id, populate_existing=True)
        if entry is None or entry.provider_request_id:
            return False
    bill = AIPlatformStatementEntry
    return (
        db.scalar(
            select(bill.id)
            .where((bill.wallet_run_id == run.id) | (bill.free_run_id == run.id))
            .limit(1)
        )
        is None
    )


def finish(
    db, user_id, run_id, *, reason=None, result=None, unsent_model_id=None, mismatched_model=None
):
    lock_wallet(db, user_id)
    run = db.get(AIWalletRun, run_id, populate_existing=True)
    if run is None or run.user_id != user_id:
        raise ApiError(404, 40401, "生成记录不存在")
    if reason == "expired" and run.expires_at > utcnow():
        db.commit()
        return run
    if (
        unsent_model_id
        or (run.dispatched_at is not None and run.policy.get("traffic_epoch"))
        or run.policy.get("supplier_budget")
    ):
        # Reference callbacks take this lock before writing the run. Re-read
        # after waiting, before any mutation can autoflush.
        ai_model_governance.lock_configuration(db)
        db.refresh(run)
    unsent = unsent_model_id and result is None and _confirmed_unsent(db, run, unsent_model_id)
    if run.state != "reserved":
        # A cancellation can commit while DNS is pending. A late transport
        # result may release cost only, never replay the user's settlement.
        if unsent:
            run.dispatched_at = None
            if run.policy.get("free_ai"):
                ai_free_budget.finish(db, run)
            else:
                ai_supplier_budget.finish(run)
        db.commit()
        return run
    at = utcnow()
    message, convo = _run_context(db, run)
    if run.expires_at <= at:
        reason = "expired"
    elif not convo or convo.request_token != run.id:
        reason = "interrupted"
    if mismatched_model and reason == "provider_model_mismatch":
        run.served_model = mismatched_model
    served_model = None
    truncated = False
    if result:
        content, inputs, outputs, truncated, served_model = result
        run.input_tokens, run.output_tokens = inputs, outputs
        run.served_model = served_model
    if not reason:
        if (
            result is None
            or not content
            or type(inputs) is not int
            or type(outputs) is not int
            or not 0 < inputs <= run.policy["input_max"]
            or not 0 < outputs <= run.policy["max_output"]
        ):
            reason = "usage_unverified"
        else:
            run.debited = _credit_cost(run.policy, inputs, outputs)

    remaining = run.debited
    for entry in run.allocation:
        bucket = db.get(AIWalletBucket, entry["bucket_id"], populate_existing=True)
        allocated = entry["units"]
        debit = min(remaining, allocated)
        if debit:
            _event(db, bucket, user_id, "settle", 0, -debit, run.id)
        refund = allocated - debit
        if refund:
            restored = refund if bucket.valid_at(at) else 0
            bucket.available += restored
            _event(
                db, bucket, user_id, "release" if restored else "expire", restored, -refund, run.id
            )
        bucket.reserved -= allocated
        remaining -= debit
    run.state = (
        "succeeded"
        if not reason
        else "canceled"
        if reason == "canceled"
        else "interrupted"
        if reason in {"expired", "interrupted"}
        else "failed"
    )
    run.reason = "output_limit" if run.state == "succeeded" and truncated else reason
    run.finished_at = at
    if message:
        message.tool_trace = _trace(run, run.reason)
        message.prompt_tokens, message.completion_tokens = run.input_tokens, run.output_tokens
        if run.state == "succeeded":
            message.content = content
    if convo and convo.request_token == run.id:
        convo.request_token = None
        convo.busy_until = None
        convo.updated_at = at
    if run.dispatched_at is not None and run.policy.get("traffic_epoch"):
        model = db.get(AIPlatformModel, run.model_id)
        connection = db.get(AIPlatformConnection, model.connection_id, populate_existing=True)
        ai_traffic.observe(db, connection, run.policy["traffic_epoch"], reason, user_id, at)
    if unsent:
        # The transport proved that no application data reached either provider.
        # Preserve the circuit observation above but release the user's quota.
        run.dispatched_at = None
    if run.policy.get("free_ai"):
        ai_free_budget.finish(db, run)
    else:
        ai_supplier_budget.finish(run)
    db.commit()
    return run


def sweep_expired(sessions):
    with sessions() as db:
        now = utcnow()
        runs = db.execute(
            select(AIWalletRun.user_id, AIWalletRun.id)
            .where(
                AIWalletRun.state == "reserved",
                AIWalletRun.expires_at <= now,
            )
            .limit(100)
        ).all()
        users = db.scalars(
            select(AIWalletBucket.user_id)
            .where(
                AIWalletBucket.expires_at <= now,
                AIWalletBucket.available > 0,
                ~refund_pending(require_hold=True),
            )
            .distinct()
            .limit(100)
        ).all()
        stale = db.scalars(
            select(AIWalletQuote.id)
            .where(
                AIWalletQuote.run_id.is_(None),
                AIWalletQuote.expires_at <= now - timedelta(days=1),
            )
            .limit(100)
        ).all()
    if stale:
        with sessions.begin() as db:
            db.execute(
                delete(AIWalletQuote).where(
                    AIWalletQuote.id.in_(stale), AIWalletQuote.run_id.is_(None)
                )
            )
    for user_id, run_id in runs:
        with sessions() as db:
            finish(db, user_id, run_id, reason="expired")
    for user_id in users:
        with sessions() as db:
            lock_wallet(db, user_id)
            for bucket in db.scalars(
                select(AIWalletBucket).where(
                    AIWalletBucket.user_id == user_id,
                    AIWalletBucket.expires_at <= now,
                    AIWalletBucket.available > 0,
                    ~refund_pending(require_hold=True),
                )
            ):
                _event(db, bucket, user_id, "expire", -bucket.available, 0)
                bucket.available = 0
            db.commit()


def receipt(run):
    return {
        "run_id": run.id,
        **ai_routing.view(run.model_id, run.policy),
        "state": run.state,
        "reason": run.reason,
        "quote_units": run.quoted_max,
        "debited_units": run.debited,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "max_output_tokens": run.policy["max_output"],
        **({"delivery_mode": "native_stream"} if run.policy.get("native_stream") else {}),
        # The model the upstream names in its reply; it can differ from the requested one.
        "served_model": run.served_model,
        "policy_version": run.policy["version"],
        **({"billing_mode": "free"} if run.policy.get("free_ai") else {}),
        **({"quote_id": run.policy["quote_id"]} if "quote_id" in run.policy else {}),
    }
