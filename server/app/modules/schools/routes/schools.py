"""本人梦校及可隐藏的共享目录示例。"""

import json
from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.deps import get_admin, get_current_user, get_db, require_enabled_feature
from app.errors import ApiError, ok
from app.models import Attachment, DeletedBuiltinSchool, School
from app.modules.schools.schemas.school import SchoolAlbumAppend, SchoolInput, SchoolUpdate
from app.serializers import iso
from app.modules.schools.services.schools import visible_schools
from app.infra.services.write_guard import account_write
from app.time import utcnow

router = APIRouter(
    prefix="/api/v1",
    tags=["schools"],
    dependencies=[Depends(require_enabled_feature("dream_school"))],
)


def require_school(db, user, key):
    row = db.scalar(visible_schools(user.id).where(School.key == key))
    if not row:
        raise ApiError(404, 40401, "院校不存在")
    return row


def personal_override(db, row, user_id):
    if row.owner_id is not None:
        return row
    override = School(
        owner_id=user_id,
        key=row.key,
        name=row.name,
        short=row.short,
        logo_key=row.logo_key,
        album_keys=row.album_keys,
        info=row.info,
        is_builtin=row.is_builtin,
        sort_order=row.sort_order,
        assets_pending=row.assets_pending,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
    db.add(override)
    return override


def validate_school_images(db, keys, user):
    from app.infra.services.attachments import can_view

    for key in set(keys) - {""}:
        row = db.scalar(
            select(Attachment).where(
                Attachment.object_key == key,
                Attachment.biz_type == "school",
                Attachment.deleted_at.is_(None),
            )
        )
        if not row or not can_view(row, user, db):
            raise ApiError(400, 40001, "院校图片必须使用校园图片上传入口生成的有效附件")


def to_dict(row: School):
    return {
        "key": row.key,
        "name": row.name,
        "short": row.short,
        "logo_key": row.logo_key or "",
        "album_keys": json.loads(row.album_keys or "[]"),
        "info": json.loads(row.info or "{}"),
        "is_builtin": bool(row.is_builtin),
        "assets_pending": bool(row.assets_pending),
        "sort_order": row.sort_order,
        "updated_at": iso(row.updated_at),
    }


@router.get("/schools")
def list_schools(db=Depends(get_db), user=Depends(get_current_user)):
    rows = db.scalars(visible_schools(user.id).order_by(School.sort_order, School.id)).all()
    return ok([to_dict(r) for r in rows])


@router.get("/schools/{key}")
def get_school(key: str, db=Depends(get_db), user=Depends(get_current_user)):
    return ok(to_dict(require_school(db, user, key)))


@router.post("/schools")
@router.post("/admin/schools", dependencies=[Depends(get_admin)], deprecated=True)
def create_school(body: SchoolInput, db=Depends(get_db), admin=Depends(get_current_user)):
    with account_write(db, admin.id):
        validate_school_images(db, [body.logo_key, *body.album_keys], admin)
        if db.scalar(visible_schools(admin.id).where(School.key == body.key)):
            raise ApiError(409, 40901, "院校标识已存在")
        now = utcnow()
        row = School(
            owner_id=admin.id,
            key=body.key,
            name=body.name,
            short=body.short or body.name,
            logo_key=body.logo_key,
            album_keys=json.dumps(body.album_keys, ensure_ascii=False),
            info=json.dumps(body.info, ensure_ascii=False),
            is_builtin=False,
            sort_order=body.sort_order,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        db.commit()
    return ok(to_dict(row))


@router.put("/schools/{key}")
@router.put("/admin/schools/{key}", dependencies=[Depends(get_admin)], deprecated=True)
def update_school(
    key: str, body: SchoolUpdate, db=Depends(get_db), admin=Depends(get_current_user)
):
    with account_write(db, admin.id):
        row = require_school(db, admin, key)
        if body.expected_updated_at is not None and body.expected_updated_at != iso(row.updated_at):
            raise ApiError(409, 40902, "院校资料已更新，请重置载入最新资料后再保存")
        validate_school_images(db, [body.logo_key or "", *(body.album_keys or [])], admin)
        row = personal_override(db, row, admin.id)
        if body.name:
            row.name = body.name
        if body.short:
            row.short = body.short
        if body.logo_key is not None:
            row.logo_key = body.logo_key
        if body.album_keys is not None:
            row.album_keys = json.dumps(body.album_keys, ensure_ascii=False)
        if body.info is not None:
            row.info = json.dumps(body.info, ensure_ascii=False)
        if body.sort_order is not None:
            row.sort_order = body.sort_order
        row.updated_at = max(utcnow(), row.updated_at + timedelta(microseconds=1))
        db.commit()
    return ok(to_dict(row))


@router.post("/schools/{key}/album")
def append_school_album(
    key: str, body: SchoolAlbumAppend, db=Depends(get_db), user=Depends(get_current_user)
):
    with account_write(db, user.id):
        row = require_school(db, user, key)
        current = json.loads(row.album_keys or "[]")
        existing_keys = set(current)
        added = list(
            dict.fromkeys(image for image in body.album_keys if image not in existing_keys)
        )
        if added:
            validate_school_images(db, added, user)
            row = personal_override(db, row, user.id)
            row.album_keys = json.dumps([*current, *added], ensure_ascii=False)
            row.updated_at = max(utcnow(), row.updated_at + timedelta(microseconds=1))
        db.commit()
    return ok(to_dict(row))


@router.delete("/schools/{key}")
def delete_school(key: str, db=Depends(get_db), user=Depends(get_current_user)):
    with account_write(db, user.id):
        row = require_school(db, user, key)
        has_shared_example = (
            row.owner_id is None
            or row.is_builtin
            or db.scalar(
                select(School.id).where(School.owner_id.is_(None), School.key == key).limit(1)
            )
            is not None
        )
        if has_shared_example and not db.get(DeletedBuiltinSchool, (user.id, key)):
            db.add(DeletedBuiltinSchool(user_id=user.id, key=key, deleted_at=utcnow()))
        if row.owner_id is not None:
            db.delete(row)
        db.commit()
    return ok()
