from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy import update as sa_update

from app.deps import audit, get_admin, get_db
from app.errors import ApiError, ok
from app.models import (
    FeatureRequest,
    User,
)
from app.modules.account.schemas.account import (
    FeatureRequestReview,
)
from app.modules.account.services.workspace import commit_workspace
from app.modules.commerce.routes.vip import FEATURE_LABELS
from app.modules.notifications.services.messages import create_message
from app.modules.operations.services import features as feature_service
from app.serializers import iso
from app.time import utcnow

router = APIRouter()


def admin_request_dict(row, user):
    return {
        "id": row.id,
        "feature": row.feature,
        "feature_label": FEATURE_LABELS.get(row.feature, row.feature),
        "reason": row.reason,
        "status": row.status,
        "review_note": row.review_note or "",
        "reviewed_at": iso(row.reviewed_at),
        "created_at": iso(row.created_at),
        "user": {"id": user.id, "nickname": user.nickname, "email": user.contact_email},
    }


@router.get("/requests")
def list_requests(status: str = "pending", db=Depends(get_db)):
    query = select(FeatureRequest, User).join(User, FeatureRequest.user_id == User.id)
    if status != "all":
        if status not in ("pending", "approved", "rejected", "revoked", "withdrawn"):
            raise ApiError(400, 40001, "未知的申请状态")
        query = query.where(FeatureRequest.status == status)
    rows = db.execute(query.order_by(FeatureRequest.id.desc()).limit(200)).all()
    return ok([admin_request_dict(r, u) for r, u in rows])


@router.post("/requests/{rid}/review")
def review_request(
    rid: int,
    body: FeatureRequestReview,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(FeatureRequest, rid)
    if not row:
        raise ApiError(404, 40401, "申请不存在")
    if row.status != "pending":
        raise ApiError(400, 40001, "该申请已处理")
    if body.action == "reject" and len(body.note.strip()) < 5:
        raise ApiError(400, 40001, "驳回原因至少5个字")
    claimed = db.execute(
        sa_update(FeatureRequest)
        .where(FeatureRequest.id == rid, FeatureRequest.status == "pending")
        .values(
            status="approved" if body.action == "approve" else "rejected",
            active_key=row.active_key if body.action == "approve" else None,
        )
    ).rowcount
    if claimed != 1:
        raise ApiError(400, 40001, "该申请已被其他管理员处理")
    row.status = "approved" if body.action == "approve" else "rejected"
    row.review_note = body.note.strip()
    row.reviewed_by = admin.id
    row.reviewed_at = utcnow()
    row.approval_source = "manual"
    if body.action == "reject":
        row.active_key = None
    user = db.get(User, row.user_id)
    label = FEATURE_LABELS.get(row.feature, row.feature)
    if row.status == "approved":
        # 审批同事务写入授权表：鉴权只读 grant，撤销后立即失效
        feature_service.grant_feature(
            db, user.id, row.feature, admin_id=admin.id, request_id=row.id
        )
        title = "功能申请已通过"
        content = f"你申请的「{label}」已通过。" + (
            f"备注：{row.review_note}" if row.review_note else ""
        )
    else:
        title = "功能申请被驳回"
        content = f"你申请的「{label}」被驳回。原因：{row.review_note or '未填写'}"
    create_message(
        db,
        user,
        "apply",
        title,
        content,
        link="/requests",
        dedupe_key=f"apply:{rid}",
        email=True,
        settings=request.app.state.settings,
    )
    audit(
        db,
        request,
        "admin.review_request",
        user_id=row.user_id,
        detail=f"{rid} {row.status} {row.review_note}".strip(),
    )
    commit_workspace(db, request)
    return ok(admin_request_dict(row, user))
