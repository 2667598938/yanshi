"""用户分群后台接口。"""

from fastapi import APIRouter, Depends, Query, Request

from app.deps import audit, get_admin, get_db
from app.errors import ApiError, ok
from app.models import UserSegment
from app.modules.account.services.workspace import commit_workspace
from app.modules.operations.schemas.segment import SegmentInput, SegmentPatch, SegmentPreview
from app.modules.operations.services import segments

router = APIRouter(prefix="/api/v1/admin/segments", tags=["segments"])


@router.get("")
def list_segments(
    include_disabled: bool = False,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    return ok(segments.list_segments(db, include_disabled=include_disabled))


@router.post("")
def create_segment(
    body: SegmentInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = segments.create_segment(db, body, admin.id)
    audit(db, request, "admin.segment.create", admin.id, detail=str(row["id"]))
    commit_workspace(db, request)
    return ok(row)


@router.post("/preview")
def preview_segment(
    body: SegmentPreview,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    total, users = segments.member_page(db, body.rules, limit=10)
    return ok(
        {
            "member_count": total,
            "sample": [
                {"id": user.id, "nickname": user.nickname, "email": user.contact_email}
                for user in users
            ],
        }
    )


@router.get("/{segment_id}")
def get_segment(segment_id: int, db=Depends(get_db), admin=Depends(get_admin)):
    row = db.get(UserSegment, segment_id)
    if not row:
        raise ApiError(404, 40401, "分群不存在")
    count = segments.member_page(db, row.rules or {})[0] if row.enabled else 0
    return ok(segments.segment_payload(row, count))


@router.patch("/{segment_id}")
def patch_segment(
    segment_id: int,
    body: SegmentPatch,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(UserSegment, segment_id)
    if not row:
        raise ApiError(404, 40401, "分群不存在")
    data = segments.patch_segment(db, row, body, admin.id)
    audit(db, request, "admin.segment.update", admin.id, detail=str(segment_id))
    commit_workspace(db, request)
    return ok(data)


@router.delete("/{segment_id}")
def disable_segment(
    segment_id: int,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(UserSegment, segment_id)
    if not row:
        raise ApiError(404, 40401, "分群不存在")
    data = segments.disable_segment(db, row, admin.id)
    audit(db, request, "admin.segment.disable", admin.id, detail=str(segment_id))
    commit_workspace(db, request)
    return ok(data)


@router.get("/{segment_id}/members")
def segment_members(
    segment_id: int,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(UserSegment, segment_id)
    if not row or not row.enabled:
        raise ApiError(404, 40401, "分群不存在或已停用")
    return ok(segments.member_profiles(db, row, offset, limit))
