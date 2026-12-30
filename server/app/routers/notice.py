"""定向公告与消息送达接口。"""

from fastapi import APIRouter, Depends, Query, Request

from ..deps import audit, get_admin, get_current_user, get_db
from ..errors import ApiError, ok
from ..models import Notice
from ..schemas.notice import NoticeInput, NoticePatch
from ..services import notices
from ..services.scheduled_inbox import locked

router = APIRouter(prefix="/api/v1", tags=["notices"])


@router.get("/notices/active")
def active(
    placement: str = Query(default="all", pattern="^(top|home|message|popup|all)$"),
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    return ok(notices.active_notices(db, user, placement))


@router.get("/admin/notices")
def admin_list(db=Depends(get_db), admin=Depends(get_admin)):
    return ok(notices.admin_list(db))


@router.post("/admin/notices")
def admin_create(
    body: NoticeInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = notices.create(db, body, admin.id)
    audit(db, request, "admin.notice.create", admin.id, detail=str(row["id"]))
    db.commit()
    return ok(row)


@router.patch("/admin/notices/{notice_id}")
def admin_patch(
    notice_id: int,
    body: NoticePatch,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = locked(db, Notice, notice_id)
    if not row:
        raise ApiError(404, 40401, "公告不存在")
    if row.status == "published":
        raise ApiError(409, 40901, "已发布公告请先撤回再编辑")
    data = notices.patch(db, row, body)
    audit(db, request, "admin.notice.update", admin.id, detail=str(notice_id))
    db.commit()
    return ok(data)


@router.post("/admin/notices/{notice_id}/publish")
def admin_publish(
    notice_id: int,
    request: Request,
    expected_version: int | None = Query(default=None, ge=1),
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = locked(db, Notice, notice_id)
    if not row:
        raise ApiError(404, 40401, "公告不存在")
    if expected_version is not None and row.version != expected_version:
        raise ApiError(409, 40901, "公告已被修改，请刷新后重新核对")
    data, sent = notices.publish(db, row)
    audit(db, request, "admin.notice.publish", admin.id, detail=f"{notice_id}:notified={sent}")
    db.commit()
    return ok({**data, "notified_users": sent})


@router.post("/admin/notices/{notice_id}/revoke")
def admin_revoke(
    notice_id: int,
    request: Request,
    expected_version: int | None = Query(default=None, ge=1),
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = locked(db, Notice, notice_id)
    if not row:
        raise ApiError(404, 40401, "公告不存在")
    if expected_version is not None and row.version != expected_version:
        raise ApiError(409, 40901, "公告已被修改，请刷新后重新核对")
    data = notices.revoke(db, row)
    audit(db, request, "admin.notice.revoke", admin.id, detail=str(notice_id))
    db.commit()
    return ok(data)


@router.get("/admin/notices/{notice_id}/stats")
def admin_stats(notice_id: int, db=Depends(get_db), admin=Depends(get_admin)):
    row = db.get(Notice, notice_id)
    if not row:
        raise ApiError(404, 40401, "公告不存在")
    return ok(notices.stats(db, row))
