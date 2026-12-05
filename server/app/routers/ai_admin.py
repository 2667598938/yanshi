"""Owner AI 管理接口，凭据仅在创建和轮换请求中接收。"""

import asyncio

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from ..deps import audit, get_db
from ..errors import ok
from ..services import ai, ai_model_registry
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
            catalog = await ai.fetch_models(
                connection.endpoint, connection.api_key, connection.provider_id, client=client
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
