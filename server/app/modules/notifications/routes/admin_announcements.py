import json

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy import update as sa_update

from app.deps import audit, get_admin, get_db
from app.errors import ApiError, ok
from app.models import (
    Announcement,
)
from app.modules.account.schemas.account import (
    AnnouncementInput,
    AnnouncementUpdate,
)
from app.modules.account.services.workspace import commit_workspace
from app.serializers import iso

router = APIRouter()


@router.post("/announcements")
def create_announcement(
    body: AnnouncementInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = Announcement(content=body.content, created_by=admin.id)
    db.add(row)
    audit(db, request, "admin.create_announcement", user_id=admin.id)
    commit_workspace(db, request)
    db.refresh(row)
    return ok(
        {
            "id": row.id,
            "content": row.content,
            "is_active": row.is_active,
            "revision": row.revision,
            "created_at": iso(row.created_at),
        }
    )


@router.put("/announcements/{ann_id}")
def update_announcement(
    ann_id: int, body: AnnouncementUpdate, request: Request, db=Depends(get_db)
):
    row = db.get(Announcement, ann_id)
    if not row:
        raise ApiError(404, 40401, "公告不存在")
    expected = body.expected_revision or row.revision
    if row.revision != expected:
        raise ApiError(409, 40902, "公告已修改，请刷新后重试")
    before = {
        "content": row.content,
        "is_active": row.is_active,
        "revision": row.revision,
    }
    values = body.model_dump(exclude_none=True, exclude={"expected_revision"})
    if not values:
        raise ApiError(400, 40001, "没有变更内容")
    values["revision"] = expected + 1
    changed = db.execute(
        sa_update(Announcement)
        .where(Announcement.id == ann_id, Announcement.revision == expected)
        .values(**values)
    ).rowcount
    if not changed:
        db.rollback()
        raise ApiError(409, 40902, "公告已被其他请求修改")
    audit(
        db,
        request,
        "admin.update_announcement",
        detail=json.dumps({"id": ann_id, "before": before, "after": values}, ensure_ascii=False),
    )
    commit_workspace(db, request)
    db.refresh(row)
    return ok(
        {
            "id": row.id,
            "content": row.content,
            "is_active": row.is_active,
            "revision": row.revision,
        }
    )


@router.delete("/announcements/{ann_id}")
def delete_announcement(ann_id: int, request: Request, db=Depends(get_db)):
    row = db.get(Announcement, ann_id)
    if not row:
        raise ApiError(404, 40401, "公告不存在")
    db.delete(row)
    audit(db, request, "admin.delete_announcement", detail=str(ann_id))
    commit_workspace(db, request)
    return ok()


@router.get("/announcements")
def list_announcements(db=Depends(get_db)):
    rows = db.scalars(select(Announcement).order_by(Announcement.id.desc()).limit(50)).all()
    return ok(
        [
            {
                "id": r.id,
                "content": r.content,
                "is_active": r.is_active,
                "revision": r.revision,
                "created_at": iso(r.created_at),
            }
            for r in rows
        ]
    )
