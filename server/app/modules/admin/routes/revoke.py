from fastapi import APIRouter, Depends, Request
from sqlalchemy import update as sa_update

from app.deps import audit, get_admin, get_db
from app.errors import ApiError, ok
from app.models import (
    FeatureRequest,
    User,
)
from app.modules.account.services.workspace import commit_workspace
from app.modules.admin.routes.requests import admin_request_dict
from app.modules.commerce.routes.vip import FEATURE_LABELS
from app.modules.notifications.services.messages import create_message
from app.modules.operations.services import features as feature_service
from app.time import utcnow

router = APIRouter()


@router.post("/requests/{rid}/revoke")
def revoke_request(rid: int, request: Request, db=Depends(get_db), admin=Depends(get_admin)):
    row = db.get(FeatureRequest, rid)
    if not row:
        raise ApiError(404, 40401, "申请不存在")
    if row.status != "approved":
        raise ApiError(400, 40001, "只有已通过的申请可以撤销")
    claimed = db.execute(
        sa_update(FeatureRequest)
        .where(FeatureRequest.id == rid, FeatureRequest.status == "approved")
        .values(status="revoked", active_key=None)
    ).rowcount
    if claimed != 1:
        raise ApiError(400, 40001, "申请状态已变化，请刷新")
    row.status = "revoked"
    row.active_key = None
    row.review_note = (row.review_note + " / 管理员撤销").strip(" /")
    row.reviewed_by = admin.id
    row.reviewed_at = utcnow()
    feature_service.revoke_feature(db, row.user_id, row.feature, request_id=rid)
    user = db.get(User, row.user_id)
    label = FEATURE_LABELS.get(row.feature, row.feature)
    create_message(
        db,
        user,
        "apply",
        "功能授权已撤销",
        f"你申请的「{label}」审批授权已撤销；其他有效VIP或授权仍保留。",
        link="/requests",
        dedupe_key=f"apply-revoke:{rid}",
        email=True,
        settings=request.app.state.settings,
    )
    audit(db, request, "admin.revoke_request", user_id=row.user_id, detail=str(rid))
    commit_workspace(db, request)
    return ok(admin_request_dict(row, user))
