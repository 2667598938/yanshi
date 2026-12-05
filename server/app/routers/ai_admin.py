"""Owner AI 管理接口，凭据仅在创建和轮换请求中接收。"""

import asyncio
import json
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictInt

from ..deps import audit, get_db
from ..errors import ApiError, ok
from ..services import ai_capability_probe, ai_gateway, ai_model_governance as governance, ai_model_registry, ai_probe_budget
from ..services import ai_platform_connections as connections
from ..services.ai_owner import get_ai_owner, require_ai_owner_step_up
from ..services.outbound import platform_catalog_client
from ..time import utcnow

router = APIRouter(prefix="/api/v1/admin/ai", tags=["admin-ai"])


class ConnectionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    provider_id: str = Field(min_length=1, max_length=24)
    endpoint: str = Field(default="", max_length=200)
    display_name: str = Field(min_length=1, max_length=80)
    api_key: SecretStr = Field(min_length=8, max_length=400)


class ConnectionRevision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_revision: int = Field(ge=1, strict=True)


class ConnectionUpdate(ConnectionRevision):
    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    enabled: bool | None = Field(default=None, strict=True)


class CredentialRotate(ConnectionRevision):
    api_key: SecretStr = Field(min_length=8, max_length=400)


class ModelChange(ConnectionRevision):
    upstream_model_id: str = Field(min_length=1, max_length=200)
    upstream_version: str = Field(max_length=128)

    def identity(self, connection_id):
        return connection_id, self.upstream_model_id, self.upstream_version


class ModelTransition(ModelChange):
    action: Literal["publish", "unpublish", "disable", "retire"]


class ModelAccess(ModelChange):
    user_ids: list[StrictInt] = Field(max_length=200)
    roles: list[Literal["member", "admin"]] = Field(max_length=2)
    memberships: list[Literal["free", "vip"]] = Field(max_length=2)


class ModelProbe(ModelChange):
    capability: str = Field(min_length=1, max_length=32)
    expected_max_cost_micros: int = Field(ge=1, strict=True)
    expected_currency: Literal["USD", "CNY"]


def _save(db, request, action, item):
    detail = (
        f"connection_id={item['connection_id']} "
        f"revision={item['revision']} credential_version={item['credential_version']}"
    )
    audit(db, request, action, detail=detail)
    db.commit()
    return ok(item)


@router.get("/connections")
def list_connections(owner=Depends(get_ai_owner), db=Depends(get_db)):
    return ok(connections.list_connections(db))


@router.get("/connections/{connection_id}")
def get_connection(connection_id: str, owner=Depends(get_ai_owner), db=Depends(get_db)):
    return ok(connections.get_connection(db, connection_id))


@router.post("/connections", status_code=201)
def create_connection(
    body: ConnectionCreate,
    request: Request,
    owner=Depends(require_ai_owner_step_up),
    db=Depends(get_db),
):
    item = connections.create_connection(
        db,
        request.app.state.settings,
        request.app.state.secret,
        provider_id=body.provider_id,
        endpoint=body.endpoint,
        display_name=body.display_name,
        api_key=body.api_key.get_secret_value(),
    )
    return _save(db, request, "ai.platform.create", item)


@router.patch("/connections/{connection_id}")
def update_connection(
    connection_id: str,
    body: ConnectionUpdate,
    request: Request,
    owner=Depends(require_ai_owner_step_up),
    db=Depends(get_db),
):
    item = connections.update_connection(
        db,
        connection_id,
        expected_revision=body.expected_revision,
        display_name=body.display_name,
        enabled=body.enabled,
    )
    return _save(db, request, "ai.platform.update", item)


@router.post("/connections/{connection_id}/rotate")
def rotate_credential(
    connection_id: str,
    body: CredentialRotate,
    request: Request,
    owner=Depends(require_ai_owner_step_up),
    db=Depends(get_db),
):
    item = connections.rotate_credential(
        db,
        request.app.state.settings,
        request.app.state.secret,
        connection_id,
        expected_revision=body.expected_revision,
        api_key=body.api_key.get_secret_value(),
    )
    return _save(db, request, "ai.platform.rotate", item)


@router.get("/connections/{connection_id}/models")
def list_models(
    connection_id: str,
    offset: int = Query(default=0, ge=0, le=1_000_000),
    limit: int = Query(default=200, ge=1, le=200),
    owner=Depends(get_ai_owner),
    db=Depends(get_db),
):
    return ok(ai_model_registry.list_models(db, connection_id, offset=offset, limit=limit))


@router.post("/connections/{connection_id}/models/sync")
async def sync_models(
    connection_id: str, request: Request, owner=Depends(require_ai_owner_step_up), db=Depends(get_db)
):
    state = request.app.state
    started_at = utcnow()
    connection = connections.connection_for_execution(db, state.settings, state.secret, connection_id)
    db.rollback()
    state.transient.limit(f"ai-catalog-sync:{connection.connection_id}", 3, 60)

    def verify_connection():
        with state.session_factory() as current:
            connections.require_current_execution(current, connection)

    async def authorize_page(_request):
        # Each page is a separate dispatch. Its result still has to pass the write CAS.
        await asyncio.to_thread(verify_connection)

    try:
        async with asyncio.timeout(20), platform_catalog_client(connection.endpoint) as client:
            client.event_hooks["request"].append(authorize_page)
            catalog = await ai_gateway.discover_models(
                state.settings, connection.provider_id, connection.endpoint, connection.api_key, client=client
            )
        error_code = catalog.error["code"] if catalog.error else None
        models = None if error_code else catalog.entries
    except TimeoutError:
        error_code, models = "AI_UPSTREAM_TIMEOUT", None

    result = ai_model_registry.save_refresh(
        db,
        connection.connection_id,
        expected_revision=connection.revision,
        credential_version=connection.credential_version,
        started_at=started_at,
        models=models,
        error_code=error_code,
    )
    outcome = result["last_error_code"] if result["health_status"] == "catalog_error" else "ok"
    audit(db, request, "ai.platform.catalog_sync",
          detail=f"connection_id={connection.connection_id} result={outcome}")
    db.commit()
    return ok(result)


def _audit_model(db, request, action, identity, **details):
    audit(db, request, f"ai.platform.model.{action}", detail=json.dumps(
        dict(connection_id=identity[0], model=identity[1], version=identity[2], **details),
        ensure_ascii=False, separators=(",", ":"),
    ))


@router.get("/connections/{connection_id}/models/governance")
def model_governance(
    connection_id: str,
    upstream_model_id: str = Query(min_length=1, max_length=200),
    upstream_version: str = Query(max_length=128),
    owner=Depends(get_ai_owner),
    db=Depends(get_db),
):
    item = governance.get_governance(db, connection_id, upstream_model_id, upstream_version)
    provider = connections.get_connection(db, connection_id)["provider_id"]
    item["supported_probes"] = sorted(ai_capability_probe.supported_capabilities(provider))
    return ok(item)


@router.post("/connections/{connection_id}/models/lifecycle")
def change_model_state(
    connection_id: str, body: ModelTransition, request: Request,
    owner=Depends(require_ai_owner_step_up), db=Depends(get_db),
):
    identity = body.identity(connection_id)
    item = governance.transition_model(db, *identity, action=body.action, expected_revision=body.expected_revision)
    _audit_model(db, request, body.action, identity, revision=item["revision"])
    db.commit()
    return ok(item)


@router.put("/connections/{connection_id}/models/access")
def replace_model_access(
    connection_id: str, body: ModelAccess, request: Request,
    owner=Depends(require_ai_owner_step_up), db=Depends(get_db),
):
    identity = body.identity(connection_id)
    item = governance.replace_access(
        db, *identity, expected_revision=body.expected_revision,
        user_ids=body.user_ids, roles=body.roles, memberships=body.memberships,
    )
    _audit_model(db, request, "access", identity, revision=item["revision"])
    db.commit()
    return ok(item)


@router.get("/connections/{connection_id}/models/probe-quote")
def probe_quote(
    connection_id: str, request: Request,
    upstream_model_id: str = Query(min_length=1, max_length=200),
    upstream_version: str = Query(max_length=128),
    capability: str = Query(min_length=1, max_length=32),
    expected_revision: int = Query(ge=1),
    owner=Depends(get_ai_owner), db=Depends(get_db),
):
    identity = (connection_id, upstream_model_id, upstream_version)
    snapshot = governance.inspect_probe(db, *identity, expected_revision=expected_revision)
    provider = connections.get_connection(db, connection_id)["provider_id"]
    ai_capability_probe.check_capability(provider, capability, snapshot["declared_context_limit"])
    return ok(ai_probe_budget.quote(request.app.state.settings, identity, capability))


@router.post("/connections/{connection_id}/models/probe")
async def probe_model(
    connection_id: str, body: ModelProbe, request: Request,
    owner=Depends(require_ai_owner_step_up), db=Depends(get_db),
):
    state = request.app.state
    identity = body.identity(connection_id)
    snapshot = governance.prepare_probe(db, *identity, expected_revision=body.expected_revision)
    connection = connections.connection_for_execution(db, state.settings, state.secret, connection_id)
    ai_capability_probe.check_capability(connection.provider_id, body.capability, snapshot["declared_context_limit"])
    price = ai_probe_budget.quote(state.settings, identity, body.capability)
    if (body.expected_max_cost_micros, body.expected_currency) != (price["max_cost_micros"], price["currency"]):
        raise ApiError(409, 40901, "实测报价已变化，请重新确认")
    ai_probe_budget.reserve(db, state.settings, price)
    _audit_model(db, request, "probe_reserved", identity, capability=body.capability, **price)
    db.commit()

    def require_current_probe():
        with state.session_factory() as current:
            connections.require_current_execution(current, connection)
            recent = governance.inspect_probe(current, *identity, expected_revision=body.expected_revision)
            if recent != snapshot:
                raise ApiError(409, 40901, "模型或目录已更新，请重新实测")

    async def authorize_request(_request):
        await asyncio.to_thread(require_current_probe)

    async with platform_catalog_client(connection.endpoint) as client:
        client.event_hooks["request"].append(authorize_request)
        proof = await ai_capability_probe.verify(
            client, connection, body.upstream_model_id, body.upstream_version, body.capability,
            context_limit=snapshot["declared_context_limit"],
        )
    item = governance.record_probe(db, snapshot, capability=body.capability, result=proof)
    _audit_model(db, request, "probe_result", identity, capability=body.capability,
                 status=proof["status"], revision=item["revision"])
    db.commit()
    return ok(item)
