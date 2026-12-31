"""用户分群后台接口。"""

from fastapi import APIRouter, Depends, Query, Request

from ..deps import get_admin, get_db
from ..errors import ApiError, ok
from ..models import UserSegment
from ..schemas.segment import SegmentInput, SegmentPatch, SegmentPreview
from ..services import segments
from ..services.marketing import audit_write as audit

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
    request_id = audit(
        db,
        request,
        "admin.segment.create",
        admin.id,
        detail=f"{row['id']}:v{row['version']}:enabled={int(row['enabled'])}",
    )
    db.commit()
    return {**ok(row), "request_id": request_id}


@router.post("/preview")
def preview_segment(
    body: SegmentPreview,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    users = segments.members_for_rules(db, body.rules)
    return ok(
        {
            "member_count": len(users),
            "sample": [
                {"id": user.id, "nickname": user.nickname, "email": user.email}
                for user in users[:10]
            ],
        }
    )


@router.get("/{segment_id}")
def get_segment(segment_id: int, db=Depends(get_db), admin=Depends(get_admin)):
    row = db.get(UserSegment, segment_id)
    if not row:
        raise ApiError(404, 40401, "分群不存在")
    count = len(segments.members_for_rules(db, row.rules or {})) if row.enabled else 0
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
    request_id = audit(
        db,
        request,
        "admin.segment.update",
        admin.id,
        detail=f"{data['id']}:v{data['version']}:enabled={int(data['enabled'])}",
    )
    db.commit()
    return {**ok(data), "request_id": request_id}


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
    request_id = audit(
        db,
        request,
        "admin.segment.disable",
        admin.id,
        detail=f"{data['id']}:v{data['version']}:enabled={int(data['enabled'])}",
    )
    db.commit()
    return {**ok(data), "request_id": request_id}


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
