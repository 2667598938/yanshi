"""定向公告与消息送达接口。"""

from fastapi import APIRouter, Depends, Query, Request

from ..deps import audit, get_admin, get_current_user, get_db
from ..errors import ApiError, ok
from ..models import Notice
from ..schemas.notice import NoticeInput, NoticePatch
from ..services import notices

router = APIRouter(prefix="/api/v1", tags=["notices"])


@router.get("/notices/active")
def active(
    placement: str = Query(default="message", pattern="^(top|home|message|popup|all)$"),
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
    return ok(
        notices.create(
            db, body, admin.id,
            before_commit=lambda row: audit(
                db, request, "admin.notice.create", admin.id, detail=str(row["id"])
            ),
        )
    )


@router.patch("/admin/notices/{notice_id}")
def admin_patch(
    notice_id: int,
    body: NoticePatch,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(Notice, notice_id)
    if not row:
        raise ApiError(404, 40401, "公告不存在")
    if row.status == "published":
        raise ApiError(409, 40901, "已发布公告请先撤回再编辑")
    return ok(
        notices.patch(
            db, row, body,
            before_commit=lambda _data: audit(
                db, request, "admin.notice.update", admin.id, detail=str(notice_id)
            ),
        )
    )


@router.post("/admin/notices/{notice_id}/publish")
def admin_publish(
    notice_id: int,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(Notice, notice_id)
    if not row:
        raise ApiError(404, 40401, "公告不存在")
    data, sent = notices.publish(
        db, row,
        before_commit=lambda result: audit(
            db, request, "admin.notice.publish", admin.id,
            detail=f"{notice_id}:notified={result[1]}",
        ),
    )
    return ok({**data, "notified_users": sent})


@router.post("/admin/notices/{notice_id}/revoke")
def admin_revoke(
    notice_id: int,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(Notice, notice_id)
    if not row:
        raise ApiError(404, 40401, "公告不存在")
    return ok(
        notices.revoke(
            db, row,
            before_commit=lambda _data: audit(
                db, request, "admin.notice.revoke", admin.id, detail=str(notice_id)
            ),
        )
    )


@router.get("/admin/notices/{notice_id}/stats")
def admin_stats(notice_id: int, db=Depends(get_db), admin=Depends(get_admin)):
    row = db.get(Notice, notice_id)
    if not row:
        raise ApiError(404, 40401, "公告不存在")
    return ok(notices.stats(db, row))
