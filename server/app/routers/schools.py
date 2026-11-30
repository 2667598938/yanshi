"""本人梦校：个人CRUD、多图相册和排序；旧全局目录仅作首次可删除示例。"""

import json
from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select

from ..deps import require_enabled_feature, get_admin, get_current_user, get_db
from ..errors import ApiError, ok
from ..models import School, Attachment, DeletedBuiltinSchool
from ..schemas.school import SchoolAlbumAppend, SchoolInput, SchoolUpdate
from ..serializers import iso
from ..services.write_guard import account_write
from ..time import utcnow

router = APIRouter(
    prefix="/api/v1",
    tags=["schools"],
    dependencies=[Depends(require_enabled_feature("dream_school"))],
)


def initialize_schools(db, user):
    """首次把全局内置目录复制给本人；之后每次调用再补发缺失的内置院校。

    补发规则（第二批）：只补全局目录里有、本人目录里没有、且本人没有主动
    删过的 key。主动删过的以 deleted_builtin_schools 登记为准，不复活；
    本人自建院校与当前梦校选择一律不动。
    """
    with account_write(db, user.id):
        db.refresh(user)
        existing = set(
            db.scalars(
                select(School.key).where(School.owner_id == user.id)
            ).all()
        )
        deleted = set(
            db.scalars(
                select(DeletedBuiltinSchool.key).where(
                    DeletedBuiltinSchool.user_id == user.id
                )
            ).all()
        )
        for source in db.scalars(
            select(School).where(School.owner_id.is_(None))
        ).all():
            if source.key in existing or source.key in deleted:
                continue
            db.add(
                School(
                    owner_id=user.id,
                    key=source.key,
                    name=source.name,
                    short=source.short,
                    logo_key=source.logo_key,
                    album_keys=source.album_keys,
                    info=source.info,
                    is_builtin=source.is_builtin,
                    sort_order=source.sort_order,
                    assets_pending=source.assets_pending,
                )
            )
        user.schools_initialized = True
        db.commit()


def owned_school(db, user, key):
    row = db.scalar(select(School).where(School.key == key, School.owner_id == user.id))
    if not row:
        raise ApiError(404, 40401, "院校不存在")
    return row


def validate_school_images(db, keys, user):
    from ..services.attachments import can_view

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
    initialize_schools(db, user)
    rows = db.scalars(
        select(School)
        .where(School.owner_id == user.id)
        .order_by(School.sort_order, School.id)
    ).all()
    return ok([to_dict(r) for r in rows])


@router.get("/schools/{key}")
def get_school(key: str, db=Depends(get_db), user=Depends(get_current_user)):
    initialize_schools(db, user)
    row = owned_school(db, user, key)
    return ok(to_dict(row))


@router.post("/schools")
@router.post("/admin/schools", dependencies=[Depends(get_admin)], deprecated=True)
def create_school(
    body: SchoolInput, db=Depends(get_db), admin=Depends(get_current_user)
):
    initialize_schools(db, admin)
    with account_write(db, admin.id):
        validate_school_images(db, [body.logo_key, *body.album_keys], admin)
        if db.scalar(
            select(School.id).where(School.key == body.key, School.owner_id == admin.id)
        ):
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
    initialize_schools(db, admin)
    with account_write(db, admin.id):
        row = owned_school(db, admin, key)
        if body.expected_updated_at is not None and body.expected_updated_at != iso(row.updated_at):
            raise ApiError(409, 40902, "院校资料已更新，请重置载入最新资料后再保存")
        validate_school_images(db, [body.logo_key or "", *(body.album_keys or [])], admin)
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
    initialize_schools(db, user)
    with account_write(db, user.id):
        row = owned_school(db, user, key)
        current = json.loads(row.album_keys or "[]")
        existing_keys = set(current)
        added = list(dict.fromkeys(image for image in body.album_keys if image not in existing_keys))
        if added:
            validate_school_images(db, added, user)
            row.album_keys = json.dumps([*current, *added], ensure_ascii=False)
            row.updated_at = max(utcnow(), row.updated_at + timedelta(microseconds=1))
        db.commit()
    return ok(to_dict(row))


@router.delete("/schools/{key}")
def delete_school(key: str, db=Depends(get_db), user=Depends(get_current_user)):
    initialize_schools(db, user)
    with account_write(db, user.id):
        row = owned_school(db, user, key)
        if row.is_builtin and not db.get(
            DeletedBuiltinSchool, (user.id, key)
        ):
            db.add(
                DeletedBuiltinSchool(
                    user_id=user.id, key=key, deleted_at=utcnow()
                )
            )
        db.delete(row)
        db.commit()
    return ok()
