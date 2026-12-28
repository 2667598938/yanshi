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
    AIPlatformModel,
    AIPlatformStatementEntry,
    AIWalletBucket,
    AIWalletEvent,
    AIWalletQuote,
    AIWalletRun,
)
from app.modules.ai.services import ai_free_budget, ai_model_governance, ai_platform_connections
from app.modules.ai.services.ai_history import conversation_messages
from app.modules.ai.services.ai_stream import assistant_message_state
from app.modules.study.services.exam import reject_during_exam
from app.serializers import iso
from app.time import utcnow

# This version uses synthetic credits only. It is unreachable in production.
POLICY = {"version": "isolated-text-v1", "input_units": 1, "output_units": 1, "max_output": 256}
QUOTE_LIFETIME = timedelta(minutes=2)
TERMINAL_REASONS = {
    "provider_failed": "AI 服务异常，请稍后重试",
    "provider_timeout": "模型服务响应超时，本次未扣额度",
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
        if expires_at <= utcnow():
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


def _refund_pending():
    """Keep the purchased bucket intact while a provider is processing its refund."""
    return (
        select(CommerceRefund.id)
        .join(CommerceOrder, CommerceOrder.id == CommerceRefund.order_id)
        .where(
            CommerceRefund.status == "processing",
            CommerceRefund.user_id == AIWalletBucket.user_id,
            CommerceOrder.user_id == AIWalletBucket.user_id,
            AIWalletBucket.grant_key == "commerce:" + CommerceOrder.order_no,
        )
        .exists()
    )


def balance(db, user_id):
    now = utcnow()
    rows = db.execute(
        select(AIWalletBucket, _refund_pending())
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
            ~_refund_pending(),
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
            page.c.available,
            page.c.reserved,
            *_ledger_columns(page.c.id),
        )
        .outerjoin(AIWalletEvent, AIWalletEvent.bucket_id == page.c.id)
        .group_by(
            page.c.id,
            page.c.scope,
            page.c.available,
            page.c.reserved,
        )
        .order_by(page.c.id)
    ).all()
    errors = _allocation_drift(db, AIWalletRun.user_id == user_id) if rows else set()
    items = [
        {
            "bucket_id": row.id,
            "scope": row.scope,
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
            func.sum(event.reserved_delta).label("outstanding"),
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
            AIPlatformStatementEntry.free_run_id == AIFreeReservation.run_id,
        )
        .where(AIWalletRun.id == run_id)
    ).one_or_none()
    if row is None:
        raise ApiError(404, 40401, "生成记录不存在")
    run, held, debited, outstanding, invalid, reservation, statement = row
    expected_outstanding = run.quoted_max if run.state == "reserved" else 0
    return {
        **receipt(run),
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
        **(
            {
                "provider_request_id": reservation.provider_request_id,
                "supplier_statement_id": statement.id if statement else None,
                "supplier_currency": reservation.currency,
            }
            if reservation
            else {}
        ),
        "ledger_held_units": int(held or 0),
        "ledger_debited_units": int(debited or 0),
        "ledger_outstanding_units": int(outstanding or 0),
        "consistent": not invalid
        and not _allocation_drift(db, AIWalletRun.id == run_id)
        and (held or 0) == run.quoted_max
        and (debited or 0) == run.debited
        and (outstanding or 0) == expected_outstanding,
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
        raise ApiError(400, 40022, "隔离验收仅支持普通文本")


def _request_hash(body):
    return hashlib.sha256(
        body.model_dump_json(exclude={"request_id", "quote_id"}).encode()
    ).hexdigest()


def _context_hash(messages):
    return hashlib.sha256(json.dumps(messages, ensure_ascii=False).encode()).hexdigest()


def _eligible_model(db, user_id, model_id):
    # Any model the administrator has published and this user may use can carry a conversation.
    eligible = ai_model_governance.catalog(db, user_id)["models"]
    if not any(item["id"] == model_id and "text" in item["capabilities"] for item in eligible):
        raise ApiError(403, 40321, "该模型当前未发布或未授权")
    return db.get(AIPlatformModel, model_id)


def _prepare_context(db, user_id, body, at):
    convo, history = None, []
    if body.conversation_id is not None:
        convo = db.get(AIConversation, body.conversation_id)
        if convo is None or convo.user_id != user_id:
            raise ApiError(404, 40401, "对话不存在")
        if convo.busy_until and convo.busy_until > at:
            raise ApiError(409, 40901, "该对话仍在生成回答")
        history = list(
            db.scalars(conversation_messages(convo.id).order_by(AIMessage.id.desc()).limit(8))
        )
    messages = [{"role": "user", "content": body.content}]
    size = len(body.content.encode()) + 128
    # Reserve the current question first. Add complete, consecutive turns newest first.
    # An orphaned assistant reply is invalid input for some providers.
    for index in range(0, len(history) - 1, 2):
        answer, question = history[index : index + 2]
        if (
            answer.role != "assistant"
            or question.role != "user"
            or not all(row.content and row.image_keys in ("[]", None) for row in (question, answer))
            or assistant_message_state(json.loads(answer.tool_trace or "{}")) != "succeeded"
        ):
            break
        turn_size = len(question.content.encode()) + len(answer.content.encode()) + 128
        if size + turn_size > db.info["settings"].ai_history_budget_bytes:
            break
        messages[:0] = [{"role": row.role, "content": row.content} for row in (question, answer)]
        size += turn_size
    return convo, messages, size


def _policy_for_model(model, input_max, free=False):
    if free:
        return {
            **POLICY,
            "version": "isolated-free-text-v1",
            "input_units": 0,
            "output_units": 0,
            "input_max": input_max,
            "free_ai": True,
        }
    published = (model.user_credit_pricing or {}).get("published")
    if published is None:
        # Existing isolated fixture traffic can continue without a configured model price.
        return {**POLICY, "input_max": input_max}
    return {**published, "input_max": input_max}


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


def create_quote(db, user_id, body):
    _validate_text(body)
    lock_wallet(db, user_id)
    reject_during_exam(db, user_id)
    at = utcnow()
    model = _eligible_model(db, user_id, str(body.model_id))
    _, messages, size = _prepare_context(db, user_id, body, at)
    policy = _policy_for_model(model, size, db.info["settings"].ai_isolated_free_enabled)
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
        "expires_at": quote.expires_at.isoformat() + "Z",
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
        select(AIWalletRun).where(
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

    model = _eligible_model(db, user.id, str(body.model_id))
    at = utcnow()
    convo, messages, size = _prepare_context(db, user.id, body, at)
    free = db.info["settings"].ai_isolated_free_enabled
    quote = db.get(AIWalletQuote, quote_id) if quote_id else None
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
    if convo is None:
        convo = AIConversation(user_id=user.id, scene=body.scene, title=body.content[:20])
        db.add(convo)
        db.flush()
    policy = (
        {**quote.policy, "quote_id": quote.id} if quote else _policy_for_model(model, size, free)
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
    if free:
        ai_free_budget.reserve(db, run, model.connection_id, at)
    else:
        run.allocation = _reserve(db, user.id, run.id, run.quoted_max, at)
    if quote:
        quote.run_id = run.id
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


def claim_dispatch(db, user_id, run_id, *, generation_timeout=DEFAULT_AI_GENERATION_TIMEOUT):
    lock_wallet(db, user_id)
    run = db.get(AIWalletRun, run_id, populate_existing=True)
    at = utcnow()
    if run.state != "reserved" or run.dispatched_at is not None or run.expires_at <= at:
        db.commit()
        return None
    if run.policy.get("free_ai") and not ai_free_budget.can_dispatch(db, run, at):
        db.commit()
        return None
    message = db.get(AIMessage, run.message_id)
    convo = db.get(AIConversation, message.conversation_id) if message else None
    if convo is None or convo.request_token != run.id:
        db.commit()
        return None
    # The short queue lease ends here. The conversation and its reservation stay
    # together through the upstream deadline and final settlement.
    run.expires_at = at + timedelta(seconds=generation_timeout + 30)
    convo.busy_until = run.expires_at
    run.dispatched_at = at
    db.commit()
    return run


def finish(db, user_id, run_id, *, reason=None, result=None):
    lock_wallet(db, user_id)
    run = db.get(AIWalletRun, run_id, populate_existing=True)
    if run is None or run.user_id != user_id:
        raise ApiError(404, 40401, "生成记录不存在")
    if run.state != "reserved" or (reason == "expired" and run.expires_at > utcnow()):
        db.commit()
        return run
    at = utcnow()
    message = db.get(AIMessage, run.message_id) if run.message_id else None
    convo = db.get(AIConversation, message.conversation_id) if message else None
    if run.expires_at <= at:
        reason = "expired"
    elif not convo or convo.request_token != run.id:
        reason = "interrupted"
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
            or not 0 <= inputs <= run.policy["input_max"]
            or not 0 <= outputs <= run.policy["max_output"]
        ):
            reason = "usage_unverified"
        else:
            run.debited = _credit_cost(run.policy, inputs, outputs)

    remaining = run.debited
    for entry in run.allocation:
        bucket = db.get(AIWalletBucket, entry["bucket_id"])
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
    if run.policy.get("free_ai"):
        ai_free_budget.finish(db, run)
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
                ~_refund_pending(),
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
                    ~_refund_pending(),
                )
            ):
                _event(db, bucket, user_id, "expire", -bucket.available, 0)
                bucket.available = 0
            db.commit()


def receipt(run):
    return {
        "run_id": run.id,
        "state": run.state,
        "reason": run.reason,
        "quote_units": run.quoted_max,
        "debited_units": run.debited,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        # The model the upstream names in its reply; it can differ from the requested one.
        "served_model": run.served_model,
        "policy_version": run.policy["version"],
        **({"billing_mode": "free"} if run.policy.get("free_ai") else {}),
        **({"quote_id": run.policy["quote_id"]} if "quote_id" in run.policy else {}),
    }
