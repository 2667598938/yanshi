"""错题 · 用户自定义错误类型。预置 6 类不落库，自定义类型按用户隔离。"""

import hashlib

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..database import begin_development_transaction
from ..deps import get_current_user, get_db
from ..errors import ApiError, ok
from ..models import User, UserErrorType
from ..schemas.account import ErrorTypeInput
from ..serializers import iso

router = APIRouter(prefix="/api/v1/mistake", tags=["mistake"])

PRESETS = [
    {"id": "calc", "name": "计算失误"},
    {"id": "concept", "name": "概念不清"},
    {"id": "review", "name": "审题错误"},
    {"id": "method", "name": "思路/方法"},
    {"id": "careless", "name": "粗心大意"},
    {"id": "other", "name": "其他"},
]


def _custom_name(body: ErrorTypeInput) -> str:
    # Mistakes store a preset ID or a snapshot of the custom label in one field.
    name = body.name.strip()
    if any(name in (item["id"], item["name"]) for item in PRESETS):
        raise ApiError(409, 40901, "名称与系统预置类型重复")
    return name


def _lock_catalogue(db, uid):
    # Serialize the limit check and all edits for one account, even for an empty list.
    if (
        db.get_bind().dialect.name == "sqlite"
        and not db.connection().connection.driver_connection.in_transaction
    ):
        begin_development_transaction(db)
    db.scalar(select(User.id).where(User.id == uid).with_for_update())


def _version(row):
    # Include creation time because SQLite may reuse the last deleted ID.
    state = f"v2:{row.id}:{row.created_at.isoformat()}:{row.revision}:{row.name}"
    return hashlib.sha256(state.encode()).hexdigest()


def _dict(row):
    return {
        "id": row.id,
        "name": row.name,
        "created_at": iso(row.created_at),
        "version": _version(row),
    }


def _editable(db, uid, tid, expected_version):
    _lock_catalogue(db, uid)
    row = db.get(UserErrorType, tid)
    if not row or row.user_id != uid:
        raise ApiError(404, 40401, "错误类型不存在")
    # Earlier clients do not send a version. Check new requests under the same
    # lock as the edit, after verifying the entry belongs to this account.
    if expected_version is not None and expected_version != _version(row):
        raise ApiError(409, 40901, "此错因已变更，请核对最新名称。")
    return row


@router.get("/error-types")
def list_error_types(user=Depends(get_current_user), db=Depends(get_db)):
    rows = db.scalars(
        select(UserErrorType).where(UserErrorType.user_id == user.id).order_by(UserErrorType.id)
    ).all()
    return ok({"presets": PRESETS, "custom": [_dict(r) for r in rows]})


@router.post("/error-types")
def create_error_type(body: ErrorTypeInput, user=Depends(get_current_user), db=Depends(get_db)):
    _lock_catalogue(db, user.id)
    total = len(db.scalars(select(UserErrorType.id).where(UserErrorType.user_id == user.id)).all())
    if total >= 30:
        raise ApiError(400, 40001, "自定义错误类型最多 30 个")
    row = UserErrorType(user_id=user.id, name=_custom_name(body))
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, 40901, "该类型已存在") from None
    return ok(_dict(row))


@router.put("/error-types/{tid}")
def rename_error_type(
    tid: int,
    body: ErrorTypeInput,
    expected_version: str | None = None,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    row = _editable(db, user.id, tid, expected_version)
    name = _custom_name(body)
    if name != row.name:
        row.name = name
        row.revision += 1
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, 40901, "该类型已存在") from None
    return ok(_dict(row))


@router.delete("/error-types/{tid}")
def delete_error_type(
    tid: int,
    expected_version: str | None = None,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    row = _editable(db, user.id, tid, expected_version)
    db.delete(row)
    db.commit()
    return ok()
