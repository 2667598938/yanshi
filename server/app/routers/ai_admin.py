import json
import re
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import UUID4, BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from ..deps import get_admin, get_current_user, get_db
from ..errors import ApiError, ok
from ..models import Config, User
from ..models.ai import (
    AIPlatformAttempt,
    AIPlatformAudit,
    AIPlatformConnection,
    AIPlatformModel,
    AIPlatformRouting,
    AIPlatformStatementEntry,
    AIWalletRun,
)
from ..schemas.ai import (
    AIConnectionCreate,
    AIConnectionPatch,
    AIKeyRotation,
    AIModelCreate,
    AIModelGrantInput,
    AIModelPatch,
    AIPlatformChatInput,
    AIProbeInput,
    AIRoutingInput,
    AIStatementEntryInput,
    AIWalletRunInput,
)
from ..serializers import iso
from ..services import (
    ai_billing_gate,
    ai_capability_probe,
    ai_free_budget,
    ai_gateway,
    ai_model_governance,
    ai_model_registry,
    ai_platform_connections,
    ai_probe_budget,
    ai_supplier_budget,
    ai_usage,
    ai_wallet,
    ai_wallet_source,
    ai_wallet_stream,
    commerce,
)
from ..time import utcnow

router = APIRouter(prefix="/api/v1/admin/ai", tags=["admin-ai"], dependencies=[Depends(get_admin)])
catalog_router = APIRouter(prefix="/api/v1/ai", tags=["ai"])
wallet_cancel_router = APIRouter(prefix="/api/v1/ai", tags=["ai"])
PageSize = Annotated[int, Query(ge=1, le=100)]
BeforeID = Annotated[int | None, Query(gt=0)]


@catalog_router.get("/catalog")
def catalog(user=Depends(get_current_user), db=Depends(get_db)):
    return ok(ai_gateway.user_catalog(db, user.id))


def require_isolated_wallet(request: Request):
    if not request.app.state.settings.ai_isolated_wallet_ready:
        ai_gateway.require_user_settlement()


def get_isolated_wallet_user(request: Request, user=Depends(get_current_user)):
    require_isolated_wallet(request)
    return user


class WalletGrant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: int = Field(strict=True, gt=0, le=2147483647)
    grant_key: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._:-]+$")
    units: int = Field(strict=True, ge=1, le=1_000_000)
    scope: Literal["general", "local_only"] = "general"
    expires_at: datetime


class WalletCancel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: UUID4


@catalog_router.post("/quotes")
def create_wallet_quote(
    body: AIPlatformChatInput,
    request: Request,
    user=Depends(get_isolated_wallet_user),
    db=Depends(get_db),
):
    request.app.state.transient.limit(f"ai-wallet-quote:{user.id}", 20, 60)
    return ok(ai_wallet.create_quote(db, user.id, body))


@catalog_router.post("/runs")
def create_platform_run(
    body: AIWalletRunInput,
    request: Request,
    user=Depends(get_isolated_wallet_user),
    db=Depends(get_db),
    idempotency_key: Annotated[str | None, Header()] = None,
):
    if idempotency_key is not None and not re.fullmatch(r"[A-Za-z0-9._:-]{1,80}", idempotency_key):
        raise ApiError(400, 40022, "无效的请求键")
    body_key = str(body.request_id) if body.request_id else None
    if body_key and idempotency_key and body_key != idempotency_key:
        raise ApiError(400, 40022, "请求键不一致")
    request.app.state.transient.limit(f"ai-wallet-run:{user.id}", 20, 60)
    try:
        run, provider, call = ai_wallet.begin_run(
            db,
            user,
            body,
            idempotency_key or body_key or str(uuid4()),
            str(body.quote_id) if body.quote_id else None,
        )
    except Exception:
        db.rollback()
        raise
    return ai_wallet_stream.stream_run(
        request.app.state.session_factory, run, provider, call, settings=request.app.state.settings
    )


@catalog_router.get("/credit-availability")
def credit_availability(user=Depends(get_current_user), db=Depends(get_db)):
    settings = db.info["settings"]
    status = ai_billing_gate.credit_status(db, user.id)
    balance = ai_wallet.balance(db, user.id)
    enabled = status["reason"] is None
    payment = commerce.manual_purchasable(db, settings) or commerce.purchasable(db, settings)
    return ok(
        {
            **status,
            "balance": balance,
            "can_spend": enabled and balance["available"] > 0,
            "spend_reason": status["reason"]
            or ("empty_balance" if not balance["available"] else None),
            "can_buy_credits": enabled and payment,
            "purchase_reason": status["reason"] or ("payment_disabled" if not payment else None),
        }
    )


@catalog_router.get("/wallet")
def wallet_summary(request: Request, user=Depends(get_current_user), db=Depends(get_db)):
    require_isolated_wallet(request)
    return ok(ai_wallet.balance(db, user.id))


@catalog_router.get("/runs/{run_id}/receipt")
def wallet_run_receipt(
    run_id: UUID4, request: Request, user=Depends(get_current_user), db=Depends(get_db)
):
    require_isolated_wallet(request)
    run = db.get(AIWalletRun, str(run_id))
    if run is None or run.user_id != user.id:
        raise ApiError(404, 40401, "生成记录不存在")
    return ok(ai_wallet.receipt(run))


@wallet_cancel_router.post("/messages/{message_id}/cancel")
def cancel_wallet_run(
    message_id: int, body: WalletCancel, user=Depends(get_current_user), db=Depends(get_db)
):
    run = db.get(AIWalletRun, str(body.run_id))
    if run is None or run.user_id != user.id or run.message_id != message_id:
        raise ApiError(404, 40401, "生成记录不存在")
    run = ai_wallet.finish(db, user.id, run.id, reason="canceled")
    return ok({"state": run.state, "run_id": run.id, "message_id": message_id})


@router.post("/wallet/grants")
def grant_wallet(body: WalletGrant, request: Request, actor=Depends(get_admin), db=Depends(get_db)):
    require_isolated_wallet(request)
    if body.expires_at.tzinfo is None:
        raise ApiError(400, 40022, "到期时间须带时区")
    try:
        expiry = body.expires_at.astimezone(UTC).replace(tzinfo=None)
    except OverflowError:
        raise ApiError(400, 40022, "到期时间超出 UTC 日期范围") from None
    bucket_id = ai_wallet.grant(
        db, body.user_id, actor.id, body.grant_key, body.units, expiry, scope=body.scope
    )
    return ok({"bucket_id": bucket_id})


@router.get("/wallet/grants")
def recent_grants(
    request: Request,
    user_id: Annotated[int, Query(gt=0)],
    before_id: BeforeID = None,
    limit: PageSize = 20,
    actor=Depends(get_admin),
    db=Depends(get_db),
):
    require_isolated_wallet(request)
    ai_wallet_source.lock_for_lookup(db, user_id)
    return ok(ai_wallet_source.recent(db, user_id, actor.id, before_id, limit))


@router.get("/wallet/grants/{grant_key}")
def grant_receipt(
    grant_key: str,
    request: Request,
    user_id: Annotated[int, Query(gt=0)],
    actor=Depends(get_admin),
    db=Depends(get_db),
):
    require_isolated_wallet(request)
    return ok(ai_wallet.grant_receipt(db, user_id, actor.id, grant_key))


@router.get("/wallet/reconciliation")
def wallet_reconciliation(
    request: Request,
    user_id: Annotated[int, Query(gt=0)],
    after_id: Annotated[int, Query(ge=0)] = 0,
    sources: bool = False,
    limit: PageSize = 50,
    db=Depends(get_db),
):
    require_isolated_wallet(request)
    return ok(ai_wallet.reconcile_buckets(db, user_id, after_id, limit, sources=sources))


@router.get("/wallet/reconciliation/runs/{run_id}")
def reconcile_wallet_run(run_id: UUID4, request: Request, db=Depends(get_db)):
    require_isolated_wallet(request)
    return ok(ai_wallet.reconcile_run(db, str(run_id)))


class FreeAIUserLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    daily_tokens: int = Field(ge=0, le=100_000_000, strict=True)
    daily_requests: int | None = Field(default=None, ge=0, le=100_000_000, strict=True)
    paused: bool = False


class FreeAIBudget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    daily_minor: int = Field(ge=0, le=1_000_000_000, strict=True)
    warning_percent: int = Field(ge=1, le=100, strict=True)
    paused: bool = False
    max_request_minor: int | None = Field(default=None, ge=1, le=1_000_000_000, strict=True)


def free_ai_policy_key(db, scope, target):
    if scope == "platform" and target == "default":
        return "ai_free_limits:platform"
    if scope == "users":
        if target == "default":
            return ai_free_budget.user_policy_key(target)
        user_id = (
            int(target) if target.isascii() and target.isdecimal() and len(target) <= 10 else 0
        )
        if user_id and db.get(User, user_id):
            return ai_free_budget.user_policy_key(user_id)
    if scope == "providers" and db.get(AIPlatformConnection, target):
        return f"ai_free_limits:connection:{target}"
    if scope == "models" and db.get(AIPlatformModel, target):
        return f"ai_free_limits:model:{target}"
    raise ApiError(404, 40421, "免费 AI 策略对象不存在")


def save_free_ai_policy(db, actor_id, scope, target, policy):
    ai_model_governance.lock_configuration(db)
    key = free_ai_policy_key(db, scope, target)
    before = ai_free_budget.read_policy(db, key)
    after = policy.model_dump(exclude_none=True)
    db.merge(
        Config(
            config_key=key, config_value=json.dumps(after), updated_at=utcnow(), updated_by=actor_id
        )
    )
    ai_model_governance.record_change(
        db,
        actor_id,
        "free_ai.policy.update",
        key.rsplit(":", 1)[-1],
        {
            "scope": scope,
            "before": before,
            "after": after,
        },
    )
    db.commit()
    return ok(after)


@router.get("/free-ai/policies/{scope}/{target}")
def get_free_ai_policy(
    scope: Literal["platform", "users", "providers", "models"], target: str, db=Depends(get_db)
):
    policy = ai_free_budget.read_policy(db, free_ai_policy_key(db, scope, target))
    if scope == "users" and policy is not None:
        return ok(
            FreeAIUserLimits(
                daily_tokens=policy["daily_tokens"],
                daily_requests=policy.get("daily_requests"),
                paused=policy.get("paused", False),
            ).model_dump(exclude_none=True)
        )
    return ok(policy)


@router.put("/free-ai/policies/users/{target}")
def put_free_ai_user_limits(
    target: str, body: FreeAIUserLimits, actor=Depends(get_admin), db=Depends(get_db)
):
    return save_free_ai_policy(db, actor.id, "users", target, body)


@router.get("/free-ai/usage/{scope}/{target}")
def get_free_ai_usage(
    scope: Literal["platform", "users", "providers", "models"], target: str, db=Depends(get_db)
):
    key = free_ai_policy_key(db, scope, target)
    if scope == "users":
        if target == "default":
            raise ApiError(404, 40421, "免费用量需查询具体用户")
        policy = ai_free_budget.effective_user_policy(db, int(target))
    else:
        policy = ai_free_budget.read_policy(db, key)
    return ok(ai_free_budget.summary(db, scope, target, policy, utcnow()))


@router.put("/free-ai/policies/{scope}/{target}")
def put_free_ai_budget(
    scope: Literal["platform", "providers", "models"],
    target: str,
    body: FreeAIBudget,
    actor=Depends(get_admin),
    db=Depends(get_db),
):
    if scope != "models" and body.max_request_minor is not None:
        raise ApiError(400, 40022, "单次成本上限只能设置在模型策略")
    return save_free_ai_policy(db, actor.id, scope, target, body)


def supplier_policy_key(db, scope, target):
    # Reuse existing target validation; the namespace and cost holds stay independent.
    return free_ai_policy_key(db, scope, target).replace(
        "ai_free_limits:", ai_supplier_budget.PREFIX, 1
    )


@router.get("/supplier-budgets/policies/{scope}/{target}")
def get_supplier_budget(
    scope: Literal["platform", "providers", "models"], target: str, db=Depends(get_db)
):
    return ok(ai_free_budget.read_policy(db, supplier_policy_key(db, scope, target)))


@router.put("/supplier-budgets/policies/{scope}/{target}")
def put_supplier_budget(
    scope: Literal["platform", "providers", "models"],
    target: str,
    body: FreeAIBudget,
    actor=Depends(get_admin),
    db=Depends(get_db),
):
    if (scope != "models" and body.max_request_minor is not None) or (
        scope == "models" and body.max_request_minor is None
    ):
        raise ApiError(400, 40022, "单次成本上限必须且只能设置在模型策略")
    ai_model_governance.lock_configuration(db)
    key = supplier_policy_key(db, scope, target)
    before = ai_free_budget.read_policy(db, key)
    after = body.model_dump(exclude_none=True)
    db.merge(
        Config(
            config_key=key, config_value=json.dumps(after), updated_at=utcnow(), updated_by=actor.id
        )
    )
    ai_model_governance.record_change(
        db,
        actor.id,
        "supplier_budget.policy.update",
        target,
        {"scope": scope, "before": before, "after": after},
    )
    db.commit()
    return ok(after)


@router.get("/supplier-budgets/usage/{scope}/{target}")
def supplier_budget_usage(
    scope: Literal["platform", "providers", "models"], target: str, db=Depends(get_db)
):
    policy = ai_free_budget.read_policy(db, supplier_policy_key(db, scope, target))
    return ok(ai_supplier_budget.summary(db, scope, target, policy, utcnow()))


@router.get("/overview")
def overview(request: Request, db=Depends(get_db)):
    now = utcnow()
    return ok(
        {
            "connections": db.scalar(
                select(func.count())
                .select_from(AIPlatformConnection)
                .where(AIPlatformConnection.deleted_at.is_(None))
            ),
            "models": db.scalar(
                select(func.count())
                .select_from(AIPlatformModel)
                .join(AIPlatformConnection)
                .where(AIPlatformConnection.deleted_at.is_(None))
            ),
            "routing": ai_model_governance.routing_view(db.get(AIPlatformRouting, 1)),
            "billing_ready": ai_gateway.BILLING_READY,
            "wallet_configuration": ai_supplier_budget.configuration(
                db, request.app.state.settings
            ),
            "probe_budget": ai_probe_budget.daily_budget(db, request.app.state.settings, now),
            "probe_metrics": ai_usage.platform_probe_metrics(db, now),
        }
    )


@router.get("/connections")
def connections(db=Depends(get_db)):
    rows = db.scalars(
        select(AIPlatformConnection)
        .where(AIPlatformConnection.deleted_at.is_(None))
        .order_by(AIPlatformConnection.name, AIPlatformConnection.id)
    )
    return ok({"items": [ai_platform_connections.connection_view(row) for row in rows]})


@router.post("/connections")
def create_connection(
    body: AIConnectionCreate, request: Request, actor=Depends(get_admin), db=Depends(get_db)
):
    return ok(ai_platform_connections.create(db, request.app.state.settings, actor.id, body))


@router.delete("/connections/{connection_id}")
def delete_connection(connection_id: str, actor=Depends(get_admin), db=Depends(get_db)):
    return ok(ai_platform_connections.retire(db, actor.id, connection_id))


@router.patch("/connections/{connection_id}")
def update_connection(
    connection_id: str,
    body: AIConnectionPatch,
    request: Request,
    actor=Depends(get_admin),
    db=Depends(get_db),
):
    return ok(
        ai_platform_connections.update(
            db,
            request.app.state.settings,
            actor.id,
            connection_id,
            body.model_dump(exclude_unset=True),
        )
    )


@router.post("/connections/{connection_id}/rotate")
def rotate_connection(
    connection_id: str,
    body: AIKeyRotation,
    request: Request,
    actor=Depends(get_admin),
    db=Depends(get_db),
):
    return ok(
        ai_platform_connections.update(
            db,
            request.app.state.settings,
            actor.id,
            connection_id,
            {"api_key": body.api_key},
            rotate=True,
        )
    )


@router.post("/connections/{connection_id}/test")
def test_connection(connection_id: str, request: Request, db=Depends(get_db)):
    return ok(
        ai_platform_connections.check_connection(db, request.app.state.settings, connection_id)
    )


@router.post("/connections/{connection_id}/discover")
def discover_models(
    connection_id: str, request: Request, actor=Depends(get_admin), db=Depends(get_db)
):
    return ok(
        {
            "items": ai_model_registry.discover(
                db, request.app.state.settings, actor.id, connection_id
            )
        }
    )


@router.get("/models")
def models(connection_id: str | None = None, db=Depends(get_db)):
    query = (
        select(AIPlatformModel)
        .join(AIPlatformConnection)
        .where(AIPlatformConnection.deleted_at.is_(None))
        .order_by(AIPlatformModel.name, AIPlatformModel.id)
    )
    if connection_id is not None:
        query = query.where(AIPlatformModel.connection_id == connection_id)
    return ok({"items": [ai_model_registry.model_view(row) for row in db.scalars(query)]})


@router.post("/models")
def register_model(body: AIModelCreate, actor=Depends(get_admin), db=Depends(get_db)):
    return ok(ai_model_registry.register(db, actor.id, body))


@router.patch("/models/{model_id}")
def update_model(model_id: str, body: AIModelPatch, actor=Depends(get_admin), db=Depends(get_db)):
    return ok(ai_model_registry.update(db, actor.id, model_id, body))


class UserCreditDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    input_units_per_million: int = Field(ge=0, le=1_000_000_000, strict=True)
    output_units_per_million: int = Field(ge=0, le=1_000_000_000, strict=True)
    max_output: int = Field(ge=1, le=4096, strict=True)


@router.put("/models/{model_id}/user-credit-pricing/draft")
def save_user_credit_draft(
    model_id: str, body: UserCreditDraft, actor=Depends(get_admin), db=Depends(get_db)
):
    return ok(
        ai_model_registry.update_user_credit_pricing(
            db, actor.id, model_id, draft=body.model_dump()
        )
    )


class UserCreditPublish(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: UUID4


@router.post("/models/{model_id}/user-credit-pricing/publish")
def publish_user_credit_price(
    model_id: str, body: UserCreditPublish, actor=Depends(get_admin), db=Depends(get_db)
):
    return ok(
        ai_model_registry.update_user_credit_pricing(
            db, actor.id, model_id, expected_version=str(body.version)
        )
    )


@router.put("/models/{model_id}/grants/{user_id}")
def set_grant(
    model_id: str,
    user_id: int,
    body: AIModelGrantInput,
    actor=Depends(get_admin),
    db=Depends(get_db),
):
    return ok(ai_model_registry.grant(db, actor.id, model_id, user_id, body.allowed))


@router.post("/models/{model_id}/probe")
def probe_model(
    model_id: str,
    body: AIProbeInput,
    request: Request,
    actor=Depends(get_admin),
    db=Depends(get_db),
):
    row = ai_capability_probe.probe(
        db, request.app.state.settings, actor.id, model_id, body.capability, body.max_output_tokens
    )
    requested = db.get(AIPlatformModel, row.model_id).provider_model_id
    return ok(ai_usage.platform_attempt_view(row, requested_model=requested))


@router.put("/routing")
def update_routing(body: AIRoutingInput, actor=Depends(get_admin), db=Depends(get_db)):
    return ok(ai_model_governance.set_routing(db, actor.id, body))


def _history(db, query, table, before_id, limit, serialize):
    if before_id is not None:
        query = query.where(table.id < before_id)
    rows = db.execute(query.order_by(table.id.desc()).limit(limit + 1)).all()
    return ok(
        {
            "items": [serialize(*row) for row in rows[:limit]],
            "next_before_id": rows[limit - 1][0].id if len(rows) > limit else None,
        }
    )


@router.get("/usage")
@router.get("/logs")
def attempts(
    model_id: str | None = None,
    limit: PageSize = 50,
    before_id: BeforeID = None,
    db=Depends(get_db),
):
    # The upstream ID is immutable, including after a connection is retired.
    query = (
        select(AIPlatformAttempt, AIPlatformStatementEntry, AIPlatformModel.provider_model_id)
        .outerjoin(
            AIPlatformStatementEntry, AIPlatformStatementEntry.attempt_id == AIPlatformAttempt.id
        )
        .outerjoin(AIPlatformModel, AIPlatformModel.id == AIPlatformAttempt.model_id)
    )
    if model_id is not None:
        query = query.where(AIPlatformAttempt.model_id == model_id)
    return _history(db, query, AIPlatformAttempt, before_id, limit, ai_usage.platform_attempt_view)


@router.post("/connections/{connection_id}/statement-entries")
def record_statement_entry(
    connection_id: str, body: AIStatementEntryInput, actor=Depends(get_admin), db=Depends(get_db)
):
    return ok(ai_usage.record_statement_entry(db, actor.id, connection_id, body))


@router.get("/connections/{connection_id}/statement-entries")
def statement_entries(
    connection_id: str, limit: PageSize = 50, before_id: BeforeID = None, db=Depends(get_db)
):
    ai_platform_connections.get_connection(db, connection_id, include_deleted=True)
    query = select(AIPlatformStatementEntry).where(
        AIPlatformStatementEntry.connection_id == connection_id
    )
    return _history(
        db, query, AIPlatformStatementEntry, before_id, limit, ai_usage.statement_entry_view
    )


@router.get("/audit")
def audit_history(limit: PageSize = 50, before_id: BeforeID = None, db=Depends(get_db)):
    def view(row):
        return {
            "id": row.id,
            "actor_id": row.actor_id,
            "action": row.action,
            "resource_id": row.resource_id,
            "changes": row.changes,
            "created_at": iso(row.created_at),
        }

    return _history(db, select(AIPlatformAudit), AIPlatformAudit, before_id, limit, view)
