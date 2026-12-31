"""图片附件接口（头像 / 错题 / 梦校相册）。"""

from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from pydantic import Field
from sqlalchemy import select

from ..deps import audit, get_current_user, get_db
from ..errors import ApiError, ok
from ..models import Attachment, User
from ..services import attachments as logic
from ..services.image_storage import ImageStorage

router = APIRouter(prefix="/api/v1/attachments", tags=["attachments"])


def _payload(row):
    return {
        "key": row.object_key,
        "biz_type": row.biz_type,
        "width": row.width,
        "height": row.height,
        "size": row.size_bytes,
    }


# Both routes are synchronous so FastAPI runs the complete write in a worker.
# A second request waiting on the database rate limit must not block the event
# loop that the first upload would need to resume and release its write lock.
def _save(db, settings, user, biz_type, file, avatar, max_bytes, mistake_slot=None):
    processed, size, w, h, fingerprint = logic.transform(
        file, avatar=avatar, max_bytes=max_bytes, mistake_slot=mistake_slot
    )
    try:
        row, created = logic.create_attachment(
            db, settings, user, biz_type, size, w, h, fingerprint
        )
        if created:
            storage = ImageStorage(settings)
            storage.save(row.object_key, processed, size)
        return row
    except Exception:
        db.rollback()
        raise
    finally:
        processed.close()


@router.post("/avatar")
def upload_avatar(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    if user.status != "active":
        raise ApiError(403, 40301, "当前账号状态不能上传")
    request.app.state.transient.limit(f"upload:{user.id}", 30, 60)
    settings = request.app.state.settings
    old_key = user.avatar_key
    row = _save(db, settings, user, "avatar", file, True, settings.image_max_avatar_bytes)
    user.avatar_key = row.object_key
    if old_key:
        old = logic.lock_attachments(db, keys=[old_key], owner_id=user.id)
        if old and old_key not in logic.referenced_keys(db, user.id, withdraw="avatar"):
            logic.mark_deleted(old[0])
    audit(db, request, "avatar.update", user_id=user.id)
    db.commit()
    return ok(_payload(row))


@router.post("/image")
def upload_image(
    request: Request,
    biz: Literal["mistake", "school", "inspiration", "ai", "ops", "proof"] = "mistake",
    file: UploadFile = File(...),
    mistake_slot: str | None = Form(None, min_length=1, max_length=540),
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    if user.status != "active":
        raise ApiError(403, 40301, "当前账号状态不能上传")
    if mistake_slot is not None and biz != "mistake":
        raise ApiError(400, 40001, "重试位置仅用于错题图片")
    if biz == "ops" and user.role != "admin":
        raise ApiError(403, 40301, "仅管理员可上传运营图片")
    request.app.state.transient.limit(f"upload:{user.id}", 30, 60)
    settings = request.app.state.settings
    if biz == "ai":
        from ..services.features import require_feature

        require_feature(db, user, "ai")
        if not settings.ai_vision_enabled:
            raise ApiError(403, 40310, "AI图片功能暂未开放")
    row = _save(db, settings, user, biz, file, False, settings.image_max_bytes, mistake_slot)
    db.commit()
    return ok(_payload(row))


@router.get("/view")
def view(key: str, request: Request, user: User = Depends(get_current_user), db=Depends(get_db)):
    row = db.scalar(select(Attachment).where(Attachment.object_key == key))
    if not row or not logic.can_view(row, user, db):
        raise ApiError(404, 40401, "图片不存在或无权查看")
    settings = request.app.state.settings
    storage = ImageStorage.for_attachment(settings, row)
    if row.storage_backend == "local":
        path = storage.path(key)
        if not path.is_file():
            raise ApiError(404, 40401, "图片文件不存在")
        return FileResponse(
            path, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"}
        )
    if row.biz_type in {"mistake", "ai"}:
        return Response(
            storage.read_private(key),
            media_type="image/jpeg",
            headers={"Cache-Control": "private, no-store"},
        )
    return RedirectResponse(storage.presigned_url(key), status_code=302)


@router.get("/storage")
def storage(
    request: Request,
    include_candidates: bool = False,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    settings = request.app.state.settings
    return ok(
        logic.storage_summary(
            db, user.id, settings.storage_quota_bytes, include_candidates=include_candidates
        )
    )


@router.post("/reclaim")
def reclaim(request: Request, user: User = Depends(get_current_user), db=Depends(get_db)):
    return _reclaim(request, user, db, None)


@router.post("/reclaim-selected")
def reclaim_selected(
    request: Request,
    keys: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=255)]],
        Body(min_length=1, max_length=500),
    ],
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    # A separate route prevents older servers from silently ignoring a filter
    # and reclaiming all orphans when a new client confirms just a subset.
    return _reclaim(request, user, db, set(keys))


def _reclaim(request, user, db, selected):
    rows = logic.orphan_attachments(db, user.id, lock=True)
    if selected is not None:
        rows = [row for row in rows if row.object_key in selected]
    keys = [row.object_key for row in rows]
    for row in rows:
        logic.mark_deleted(row)
    audit(db, request, "image.reclaim", user_id=user.id, detail=f"marked {len(keys)} items")
    db.commit()
    deleted, freed = logic.purge_marked(db, request.app.state.settings, keys=keys, limit=None)
    return ok(
        {
            "deleted": deleted,
            "freed_bytes": freed,
            "failed": len(keys) - deleted,
            "grace_hours": logic.ORPHAN_GRACE_HOURS,
        }
    )


@router.delete("")
def delete_attachment(
    key: str, request: Request, user: User = Depends(get_current_user), db=Depends(get_db)
):
    # Order the actor lock for the audit FK before any attachment lock.
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    matches = logic.lock_attachments(db, keys=[key])
    row = matches[0] if matches else None
    if (
        not row
        or row.deleted_at
        or (
            row.uploader_id != user.id
            and (user.role != "admin" or row.biz_type in {"mistake", "ai"})
        )
    ):
        raise ApiError(404, 40401, "图片不存在")
    logic.mark_personal_delete(db, row, user)
    audit(db, request, "image.delete", user_id=user.id, detail=key)
    db.commit()
    logic.purge_marked(db, request.app.state.settings, keys=[key])
    return ok()
