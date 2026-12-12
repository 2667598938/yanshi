"""Durable quota reservations for isolated text runs."""

import hashlib
import json
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import case, delete, func, select

from ..database import begin_development_transaction
from ..errors import ApiError
from ..models import AIConversation, AIMessage, User
from ..models.ai import (
    AIFreeReservation,
    AIHistoryFork,
    AIHistoryForkTurn,
    AIPlatformModel,
    AIPlatformStatementEntry,
    AIWalletBucket,
    AIWalletEvent,
    AIWalletQuote,
    AIWalletRun,
)
from ..time import utcnow
from . import (
    ai_free_budget,
    ai_history_forks,
    ai_model_governance,
    ai_platform_connections,
    ai_relay_preview,
    ai_scene_context,
)
from .ai_history_turns import bounded_complete_turns
from .ai_providers import ProviderError, _model_matches

# This version uses synthetic credits only. It is unreachable in production.
POLICY = {"version": "isolated-text-v1", "input_units": 1, "output_units": 1, "max_output": 256}
QUOTE_LIFETIME = timedelta(minutes=2)
TERMINAL_REASONS = {
    "provider_model_mismatch": "模型标识不一致，本次未扣额度",
    "provider_rate_limited": "模型服务暂时限流，本次未扣研时额度",
    "provider_unavailable": "模型服务暂不可用，本次未扣研时额度",
    "provider_failed": "AI 服务异常，请稍后重试",
    "provider_timeout": "模型服务响应超时，本次未扣额度",
    "provider_incomplete": "模型服务未完整返回，本次未扣额度",
    "model_unverified": "无法核实实际应答模型，本次未扣额度，供应方用量待核",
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
    lock_wallet(db, user_id)
    bucket = db.scalar(
        select(AIWalletBucket).where(
            AIWalletBucket.user_id == user_id,
            AIWalletBucket.grant_key == key,
        )
    )
    if bucket is not None:
        entry = db.scalar(
            select(AIWalletEvent).where(
                AIWalletEvent.bucket_id == bucket.id,
                AIWalletEvent.kind == "grant",
            )
        )
        if (
            entry.available_delta != units
            or bucket.expires_at != expires_at
            or bucket.scope != scope
        ):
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
    db.commit()
    return bucket.id


def balance(db, user_id):
    now = utcnow()
    rows = db.scalars(
        select(AIWalletBucket).where(
            AIWalletBucket.user_id == user_id,
            AIWalletBucket.scope == "general",
        )
    ).all()
    return {
        "available": sum(row.available for row in rows if row.expires_at > now),
        "reserved": sum(row.reserved for row in rows),
        "policy_version": POLICY["version"],
    }


def _reserve(db, user_id, run_id, maximum, at):
    if maximum == 0:
        return []
    rows = db.scalars(
        select(AIWalletBucket)
        .where(
            AIWalletBucket.user_id == user_id,
            AIWalletBucket.scope == "general",
            AIWalletBucket.expires_at > at,
            AIWalletBucket.available > 0,
        )
        .order_by(AIWalletBucket.expires_at, AIWalletBucket.id),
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
            func.count(AIWalletEvent.id).label("event_count"),
            func.coalesce(func.sum(AIWalletEvent.available_delta), 0).label("ledger_available"),
            func.coalesce(func.sum(AIWalletEvent.reserved_delta), 0).label("ledger_reserved"),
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
    items = [
        {
            "bucket_id": row.id,
            "scope": row.scope,
            "available": row.available,
            "reserved": row.reserved,
            "ledger_available": int(row.ledger_available),
            "ledger_reserved": int(row.ledger_reserved),
            "consistent": bool(
                row.event_count
                and row.available == row.ledger_available
                and row.reserved == row.ledger_reserved
            ),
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
    run, held, debited, outstanding, reservation, statement = row
    expected_outstanding = run.quoted_max if run.state == "reserved" else 0
    member_receipt = receipt(run)
    # Answer delivery, verified token counts, and supplier cost are three separate facts.
    exact_usage = (
        run.state == "succeeded"
        and run.dispatched_at is not None
        and member_receipt.get("usage_verification") != "pending"
        and type(run.input_tokens) is int
        and run.input_tokens >= 0
        and type(run.output_tokens) is int
        and run.output_tokens >= 0
        and bool(run.policy.get("requested_provider_model") and run.served_model)
        and _model_matches(run.policy["requested_provider_model"], run.served_model)
    )
    return {
        **member_receipt,
        "user_id": run.user_id,
        "model_id": run.model_id,
        "provider_usage_quality": (
            "exact" if exact_usage else "unknown" if run.dispatched_at else "not_dispatched"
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
        "consistent": (held or 0) == run.quoted_max
        and (debited or 0) == run.debited
        and (outstanding or 0) == expected_outstanding,
    }


def _public_stream_outcome(run):
    # History and the receipt must agree without copying private settlement data.
    outcome = run.stream_outcome or {}
    return {
        key: outcome[key]
        for key in ("execution_status", "delivery_evidence", "billing_status", "usage_verification")
        if key in outcome
    }


def _trace(run, reason=None):
    outcome = _public_stream_outcome(run)
    return json.dumps(
        {
            "run_id": run.id,
            "state": "waiting_first_token" if run.state == "reserved" else run.state,
            "reason": TERMINAL_REASONS.get(reason),
            **(
                {
                    "stream_outcome": outcome,
                    "terminal_reason": reason if reason in TERMINAL_REASONS else None,
                }
                if outcome
                else {}
            ),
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


def _fork_guard(db, fork_id):
    settings = db.info.get("settings")
    if fork_id is not None and (
        settings is None or settings.environment != "test" or not settings.ai_isolated_free_enabled
    ):
        raise ApiError(404, 40401, "分支未开放")


def _request_hash(body, fork_id=None):
    if fork_id is not None:
        return _context_hash(["internal-fork-v1", fork_id, _request_hash(body)])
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


def _prepare_context(db, user_id, body, at, *, fork_id=None, coverage=None):
    convo, history = None, []
    if body.conversation_id is not None:
        convo = db.get(AIConversation, body.conversation_id)
        if convo is None or convo.user_id != user_id:
            raise ApiError(404, 40401, "对话不存在")
        if convo.busy_until and convo.busy_until > at:
            raise ApiError(409, 40901, "该对话仍在生成回答")
        history = (
            []
            if fork_id is not None
            else list(
                db.scalars(
                    select(AIMessage)
                    .where(
                        AIMessage.conversation_id == convo.id,
                    )
                    .order_by(AIMessage.id.desc())
                    .limit(64)  # Bound the scan even when many recent attempts failed.
                )
            )
        )
    messages = [{"role": "user", "content": body.content}]
    # Reserve space for the whole question independently from the complete-turn history budget.
    head_size = len(body.content.encode()) + 128
    pairs, history_size = bounded_complete_turns(history, coverage=coverage)
    messages[:0] = [{"role": item.role, "content": item.content} for pair in pairs for item in pair]
    if fork_id is not None:
        fork_pairs = ai_history_forks.read_fork(db, user_id, body.conversation_id, fork_id)
        messages[:0] = [
            {"role": role, "content": content}
            for q, a in fork_pairs
            for role, content in (("user", q), ("assistant", a))
        ]
        history_size = sum(len(q.encode()) + len(a.encode()) + 128 for q, a in fork_pairs)
    system = ai_scene_context.wallet_scene_instruction(body.scene)
    if system is not None:
        messages.insert(0, {"role": "system", "content": system})
        head_size += len(system.encode("utf-8")) + 128
    return convo, messages, head_size + history_size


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


def _relay_for(db, user_id, model):
    settings = db.info["settings"]
    if not ai_relay_preview.preview_selected(settings, model.connection_id):
        return None
    try:
        return ai_relay_preview.make_preview(settings, user_id)
    except (ProviderError, ValueError):
        raise ApiError(503, 50321, "模型中转试运行不可用") from None


def _preview_policy(db, policy, relay):
    if relay is None:
        return policy
    return {
        **policy,
        "relay_preview": True,
        "max_output": db.info["settings"].ai_relay_preview_max_output,
    }


def create_quote(db, user_id, body, *, fork_id=None, stream_binding=None):
    _fork_guard(db, fork_id)
    _validate_text(body)
    lock_wallet(db, user_id)
    at = utcnow()
    model = _eligible_model(db, user_id, str(body.model_id))
    # Only public root conversations use the bounded-history projection.
    coverage = {"included_turns": 0, "omitted_by": None} if fork_id is None else None
    _, messages, size = _prepare_context(db, user_id, body, at, fork_id=fork_id, coverage=coverage)
    policy = _policy_for_model(model, size, db.info["settings"].ai_isolated_free_enabled)
    if fork_id is not None:
        policy = {**policy, "fork_id": fork_id}
    else:
        policy = _preview_policy(db, policy, _relay_for(db, user_id, model))
    if body.scene != "general":
        policy = {**policy, "scene_prompt_version": ai_scene_context.SCENE_PROMPT_VERSION}
    if stream_binding and not fork_id and not policy.get("free_ai") and not policy.get("relay_preview") and stream_binding.matches(db,user_id,model.id):
        policy={**policy,"admitted_stream_tag":stream_binding.tag}
    quote = AIWalletQuote(
        id=str(uuid4()),
        user_id=user_id,
        model_id=model.id,
        request_hash=_request_hash(body, fork_id),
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
        **({"history_coverage": coverage} if coverage is not None else {}),
        "maximum_units": quote.units,
        "available_units": available,
        "policy_version": policy["version"],
    }


def begin_run(db, user, body, request_key, quote_id=None, *, fork_id=None, stream_binding=None):
    _fork_guard(db, fork_id)
    if fork_id is not None and not quote_id:
        raise ApiError(409, 40923, "分支需要已核对的报价")
    _validate_text(body)
    lock_wallet(db, user.id)
    fingerprint = _request_hash(body, fork_id)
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
        if previous.state == "reserved" and not previous.policy.get("admitted_stream_tag"):
            raise ApiError(409, 40922, "该请求正在处理，请勿重复提交")
        db.commit()
        return previous, None, None

    model = _eligible_model(db, user.id, str(body.model_id))
    at = utcnow()
    convo, messages, size = _prepare_context(db, user.id, body, at, fork_id=fork_id)
    free = db.info["settings"].ai_isolated_free_enabled
    relay = None if fork_id is not None else _relay_for(db, user.id, model)
    quote = db.get(AIWalletQuote, quote_id) if quote_id else None
    if quote_id:
        if quote is None or quote.user_id != user.id:
            raise ApiError(404, 40421, "报价不存在")
        if (
            (quote.policy.get("admitted_stream_tag") and (not stream_binding or stream_binding.tag!=quote.policy["admitted_stream_tag"] or not stream_binding.matches(db,user.id,model.id)))
            or quote.run_id is not None
            or quote.expires_at <= at
            or quote.model_id != model.id
            or bool(quote.policy.get("free_ai")) != free
            or bool(quote.policy.get("relay_preview")) != bool(relay)
            or (
                relay
                and quote.policy["max_output"] != db.info["settings"].ai_relay_preview_max_output
            )
            or quote.request_hash != fingerprint
            or quote.context_hash != _context_hash(messages)
        ):
            raise ApiError(409, 40923, "报价已失效，请重新获取报价")
    connection = ai_platform_connections.get_connection(db, model.connection_id)
    provider = (
        None
        if fork_id is not None
        else (relay or ai_platform_connections.open_provider(connection, db.info["settings"]))
    )
    if convo is None:
        convo = AIConversation(user_id=user.id, scene=body.scene, title=body.content[:20])
        db.add(convo)
        db.flush()
    policy = (
        {**quote.policy, "quote_id": quote.id} if quote else _policy_for_model(model, size, free)
    )
    if body.scene != "general" and not quote:
        policy = {**policy, "scene_prompt_version": ai_scene_context.SCENE_PROMPT_VERSION}
    if relay:
        policy = {
            **_preview_policy(db, policy, relay),
            "relay_connection_revision": connection.revision,
            "relay_model_revision": model.revision,
        }
    policy = {**policy, "requested_provider_model": model.provider_model_id}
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
    if fork_id is not None:
        db.add(AIHistoryForkTurn(run_id=run.id, fork_id=fork_id, question=body.content))
        db.commit()
        return run, None, (model.provider_model_id, messages)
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


def claim_dispatch(db, user_id, run_id, *, stream_binding=None):
    lock_wallet(db, user_id)
    run = db.get(AIWalletRun, run_id, populate_existing=True)
    at = utcnow()
    if run is None or run.user_id != user_id:
        raise ApiError(404, 40401, "生成记录不存在")
    if run.state != "reserved" or run.dispatched_at is not None or run.expires_at <= at:
        db.commit()
        return None
    if run.policy.get("admitted_stream_tag"):
        from .ai_wallet_admitted_stream import active
        ai_model_governance.lock_configuration(db)
        if not active(db,stream_binding,run):return None
        try: _eligible_model(db,user_id,run.model_id)
        except ApiError: return None
    if fork_id := run.policy.get("fork_id"):
        fork_convo = db.scalar(
            select(AIConversation)
            .join(AIHistoryFork, AIHistoryFork.conversation_id == AIConversation.id)
            .join(AIHistoryForkTurn, AIHistoryForkTurn.fork_id == AIHistoryFork.id)
            .where(
                AIHistoryForkTurn.run_id == run.id,
                AIHistoryFork.id == fork_id,
                AIConversation.user_id == user_id,
            )
        )
        try:
            _fork_guard(db, fork_id)
            _eligible_model(db, user_id, run.model_id)
            if not fork_convo or fork_convo.request_token != run.id:
                db.commit()
                return None
            ai_history_forks.read_fork(db, user_id, fork_convo.id, fork_id)
        except ApiError:
            db.commit()
            return None
    if run.policy.get("free_ai") and not ai_free_budget.can_dispatch(db, run, at):
        db.commit()
        return None
    if run.policy.get("relay_preview"):
        # Re-check permission and configuration when the worker actually claims the request.
        ai_model_governance.lock_configuration(db)
        try:
            model = _eligible_model(db, user_id, run.model_id)
            connection = ai_platform_connections.get_connection(db, model.connection_id)
            if (
                not _relay_for(db, user_id, model)
                or connection.revision != run.policy["relay_connection_revision"]
                or model.revision != run.policy["relay_model_revision"]
            ):
                db.commit()
                return None
        except ApiError:
            db.commit()
            return None
        msg = db.get(AIMessage, run.message_id)
        convo = db.get(AIConversation, msg.conversation_id) if msg else None
        if not convo or convo.request_token != run.id:
            db.commit()
            return None
        run.expires_at = at + timedelta(
            seconds=db.info["settings"].ai_relay_preview_generation_timeout_seconds + 30
        )
        convo.busy_until = run.expires_at
    run.dispatched_at = at
    db.commit()
    return run


def finish(
    db, user_id, run_id, *, reason=None, result=None, stream_binding=None,
    delivery_evidence=None,
):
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
    turn = None
    if fork_id := run.policy.get("fork_id"):
        turn = db.scalar(
            select(AIHistoryForkTurn).where(
                AIHistoryForkTurn.run_id == run.id, AIHistoryForkTurn.fork_id == fork_id
            )
        )
        convo = db.scalar(
            select(AIConversation)
            .join(AIHistoryFork, AIHistoryFork.conversation_id == AIConversation.id)
            .where(AIHistoryFork.id == fork_id, AIConversation.user_id == user_id)
        )
        if turn is None or (result is not None and run.dispatched_at is None):
            reason = "interrupted"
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
    admitted = bool(run.policy.get("admitted_stream_tag"))
    # These are transport facts only. They are not proof that a person read
    # an answer. Missing evidence is never silently interpreted as delivery.
    prior_delivery = (run.stream_outcome or {}).get("delivery_evidence")
    delivery = (
        delivery_evidence if delivery_evidence in {"server_sent_complete", "server_sent_partial"}
        else "server_sent_partial" if prior_delivery == "server_sent_partial" else "unconfirmed"
    )
    if result and not reason and admitted:
        # Capability evidence must still match the actual selected route and
        # usage source at settlement, under the same configuration/wallet locks.
        from .ai_wallet_admitted_stream import active

        ai_model_governance.lock_configuration(db)
        if not active(db, stream_binding, run):
            reason = "usage_unverified"
    if result and not reason and not run.policy.get("relay_preview"):
        requested = run.policy.get("requested_provider_model")
        if not requested or not served_model or not _model_matches(requested, served_model):
            reason = "model_unverified"
            # Counts for a different/unidentified model are not settlement evidence.
            run.input_tokens = run.output_tokens = None
    if not reason and run.policy.get("relay_preview"):
        if not run.policy.get("free_ai") or result is None or not content:
            reason = "usage_unverified"
    elif not reason:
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
            if not admitted or delivery == "server_sent_complete":
                run.debited = _credit_cost(run.policy, inputs, outputs)

    if admitted:
        execution = "completed" if result is not None else {
            "canceled": "unknown_after_cancel",
            "provider_incomplete": "incomplete",
            "model_unverified": "model_unverified",
            "expired": "deadline",
            "provider_timeout": "deadline",
        }.get(reason, "unknown" if run.dispatched_at else "not_dispatched")
        verified = result is not None and not reason
        run.stream_outcome = {
            "execution_status": execution,
            "delivery_evidence": delivery,
            "billing_status": (
                "settled" if verified and delivery == "server_sent_complete" else "not_debited"
            ),
            "usage_verification": "verified" if verified else "pending",
        }

    remaining = run.debited
    for entry in run.allocation:
        bucket = db.get(AIWalletBucket, entry["bucket_id"])
        allocated = entry["units"]
        debit = min(remaining, allocated)
        if debit:
            _event(db, bucket, user_id, "settle", 0, -debit, run.id)
        refund = allocated - debit
        if refund:
            restored = refund if bucket.expires_at > at else 0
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
    if turn is not None and run.state == "succeeded":
        turn.answer = content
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
        **(
            {"usage_verification": "pending"}
            if run.policy.get("relay_preview")
            or run.reason in {"model_unverified", "usage_unverified"}
            or (run.policy.get("admitted_stream_tag") and run.dispatched_at and run.state != "succeeded")
            else {}
        ),
        **_public_stream_outcome(run),
        **({"billing_mode": "free"} if run.policy.get("free_ai") else {}),
        **({"quote_id": run.policy["quote_id"]} if "quote_id" in run.policy else {}),
    }
