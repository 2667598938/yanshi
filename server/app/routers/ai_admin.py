from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select

from ..deps import get_admin, get_current_user, get_db
from ..errors import ok
from ..models.ai import AIPlatformAttempt, AIPlatformAudit, AIPlatformConnection, AIPlatformModel, AIPlatformRouting
from ..schemas.ai import (
    AIConnectionCreate, AIConnectionPatch, AIKeyRotation, AIModelCreate, AIModelGrantInput,
    AIModelPatch, AIPlatformChatInput, AIProbeInput, AIRoutingInput,
)
from ..serializers import iso
from ..time import utcnow
from ..services import ai_capability_probe, ai_gateway, ai_model_governance, ai_model_registry, ai_platform_connections, ai_probe_budget, ai_usage


router = APIRouter(prefix='/api/v1/admin/ai', tags=['admin-ai'], dependencies=[Depends(get_admin)])
catalog_router = APIRouter(prefix='/api/v1/ai', tags=['ai'])
PageSize = Annotated[int, Query(ge=1, le=100)]
BeforeID = Annotated[int | None, Query(gt=0)]


@catalog_router.get('/catalog')
def catalog(user=Depends(get_current_user), db=Depends(get_db)):
    return ok(ai_gateway.user_catalog(db, user.id))


@catalog_router.post('/runs')
def create_platform_run(body: AIPlatformChatInput, user=Depends(get_current_user)):
    ai_gateway.require_user_settlement()


@router.get('/overview')
def overview(request: Request, db=Depends(get_db)):
    return ok({
        'connections': db.scalar(select(func.count()).select_from(AIPlatformConnection)),
        'models': db.scalar(select(func.count()).select_from(AIPlatformModel)),
        'routing': ai_model_governance.routing_view(db.get(AIPlatformRouting, 1)),
        'billing_ready': ai_gateway.BILLING_READY,
        'probe_budget': ai_probe_budget.daily_budget(db, request.app.state.settings, utcnow()),
    })


@router.get('/connections')
def connections(db=Depends(get_db)):
    rows = db.scalars(select(AIPlatformConnection).order_by(AIPlatformConnection.name, AIPlatformConnection.id))
    return ok({'items': [ai_platform_connections.connection_view(row) for row in rows]})


@router.post('/connections')
def create_connection(body: AIConnectionCreate, request: Request, actor=Depends(get_admin), db=Depends(get_db)):
    return ok(ai_platform_connections.create(db, request.app.state.settings, actor.id, body))


@router.patch('/connections/{connection_id}')
def update_connection(connection_id: str, body: AIConnectionPatch, request: Request,
                      actor=Depends(get_admin), db=Depends(get_db)):
    return ok(ai_platform_connections.update(
        db, request.app.state.settings, actor.id, connection_id, body.model_dump(exclude_unset=True),
    ))


@router.post('/connections/{connection_id}/rotate')
def rotate_connection(connection_id: str, body: AIKeyRotation, request: Request,
                      actor=Depends(get_admin), db=Depends(get_db)):
    return ok(ai_platform_connections.update(
        db, request.app.state.settings, actor.id, connection_id, {'api_key': body.api_key}, rotate=True,
    ))


@router.post('/connections/{connection_id}/discover')
def discover_models(connection_id: str, request: Request, actor=Depends(get_admin), db=Depends(get_db)):
    return ok({'items': ai_model_registry.discover(db, request.app.state.settings, actor.id, connection_id)})


@router.get('/models')
def models(connection_id: str | None = None, db=Depends(get_db)):
    query = select(AIPlatformModel).order_by(AIPlatformModel.name, AIPlatformModel.id)
    if connection_id is not None:
        query = query.where(AIPlatformModel.connection_id == connection_id)
    return ok({'items': [ai_model_registry.model_view(row) for row in db.scalars(query)]})


@router.post('/models')
def register_model(body: AIModelCreate, actor=Depends(get_admin), db=Depends(get_db)):
    return ok(ai_model_registry.register(db, actor.id, body))


@router.patch('/models/{model_id}')
def update_model(model_id: str, body: AIModelPatch, actor=Depends(get_admin), db=Depends(get_db)):
    return ok(ai_model_registry.update(db, actor.id, model_id, body))


@router.put('/models/{model_id}/grants/{user_id}')
def set_grant(model_id: str, user_id: int, body: AIModelGrantInput, actor=Depends(get_admin), db=Depends(get_db)):
    return ok(ai_model_registry.grant(db, actor.id, model_id, user_id, body.allowed))


@router.post('/models/{model_id}/probe')
def probe_model(model_id: str, body: AIProbeInput, request: Request, actor=Depends(get_admin), db=Depends(get_db)):
    row = ai_capability_probe.probe(db, request.app.state.settings, actor.id, model_id, body.capability)
    return ok(ai_usage.platform_attempt_view(row))


@router.put('/routing')
def update_routing(body: AIRoutingInput, actor=Depends(get_admin), db=Depends(get_db)):
    return ok(ai_model_governance.set_routing(db, actor.id, body))


def _history(db, query, table, before_id, limit, serialize):
    if before_id is not None:
        query = query.where(table.id < before_id)
    rows = db.scalars(query.order_by(table.id.desc()).limit(limit + 1)).all()
    return ok({
        'items': [serialize(row) for row in rows[:limit]],
        'next_before_id': rows[limit - 1].id if len(rows) > limit else None,
    })


@router.get('/usage')
@router.get('/logs')
def attempts(model_id: str | None = None, limit: PageSize = 50, before_id: BeforeID = None, db=Depends(get_db)):
    query = select(AIPlatformAttempt)
    if model_id is not None:
        query = query.where(AIPlatformAttempt.model_id == model_id)
    return _history(db, query, AIPlatformAttempt, before_id, limit, ai_usage.platform_attempt_view)


@router.get('/audit')
def audit_history(limit: PageSize = 50, before_id: BeforeID = None, db=Depends(get_db)):
    def view(row):
        return {
            'id': row.id, 'actor_id': row.actor_id, 'action': row.action, 'resource_id': row.resource_id,
            'changes': row.changes, 'created_at': iso(row.created_at),
        }
    return _history(db, select(AIPlatformAudit), AIPlatformAudit, before_id, limit, view)
