from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.deps import get_db
from app.errors import ok
from app.models import (
    Audit,
)
from app.serializers import iso

router = APIRouter()


@router.get("/audit-logs")
def audit_logs(
    limit: int = 100,
    before_id: int = 0,
    action: str = "",
    actor_id: int | None = None,
    db=Depends(get_db),
):
    limit = min(max(limit, 1), 200)
    query = select(Audit)
    if before_id:
        query = query.where(Audit.id < before_id)
    if action:
        query = query.where(Audit.action.contains(action[:100], autoescape=True))
    if actor_id is not None:
        query = query.where(Audit.actor_id == actor_id)
    rows = db.scalars(query.order_by(Audit.id.desc()).limit(limit)).all()
    return ok(
        [
            {
                "id": r.id,
                "user_id": r.user_id,
                "actor_id": r.actor_id,
                "action": r.action,
                "ip": r.ip,
                "detail": r.detail,
                "created_at": iso(r.created_at),
            }
            for r in rows
        ]
    )
