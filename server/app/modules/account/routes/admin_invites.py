from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from pydantic import Field

from app.deps import audit, get_admin, get_db
from app.errors import ok
from app.infra.services.transient import digest
from app.models import (
    Invite,
)
from app.modules.account.routes.admin_members import invite_dict
from app.modules.account.schemas.account import (
    InviteCreate,
)
from app.modules.account.services.security import new_invite_code
from app.modules.account.services.workspace import commit_workspace
from app.time import utcnow

router = APIRouter()


class BatchInvites(InviteCreate):
    count: int = Field(default=5, ge=1, le=100, strict=True)


@router.post("/invites/batch")
def batch_invites(
    body: BatchInvites, request: Request, user=Depends(get_admin), db=Depends(get_db)
):
    rows = []
    for _ in range(body.count):
        code = new_invite_code()
        row = Invite(
            code_hash=digest(code.upper()),
            hint=code,
            remark=body.remark,
            vip_days=body.vip_days or 0,
            kind=body.kind,
            created_by=user.id,
            expires_at=utcnow() + timedelta(days=body.expires_days) if body.expires_days else None,
        )
        db.add(row)
        rows.append(row)
    audit(db, request, "admin.batch_invites", detail=str(body.count))
    commit_workspace(db, request)
    return ok([invite_dict(row) for row in rows])
