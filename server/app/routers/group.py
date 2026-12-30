from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import Field, model_validator
from sqlalchemy import select

from ..deps import get_admin, get_current_user, get_db
from ..errors import ApiError, ok
from ..models import Room, RoomMember, User
from ..schemas.room import HeartbeatInput
from ..services.group import shared_changes, shared_records, shared_user_ids
from ..services.presence import member_states, update_presence

router = APIRouter(prefix="/api/v1", tags=["study-group"])


@router.get("/group/members")
def members(
    room_id: int | None = Query(default=None, gt=0),
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    room_scope = None
    if room_id is not None:
        room_scope = db.scalar(
            select(Room)
            .join(RoomMember)
            .where(
                RoomMember.room_id == room_id,
                RoomMember.user_id == user.id,
                RoomMember.sharing_confirmed.is_(True),
                RoomMember.share_revision != "",
                Room.dissolved_at.is_(None),
            )
        )
        if room_scope is None:
            raise ApiError(404, 40401, "请先加入该房间并确认共享")
    rows = db.scalars(
        select(User)
        .where(
            User.status == "active",
            User.id.in_(shared_user_ids(user.id, room_id)),
        )
        .order_by(User.id)
    ).all()
    states = member_states(db, user, rows, room_scope)
    return ok(
        [
            {
                "id": row.id,
                "nickname": row.nickname,
                "avatar_key": "" if states[row.id]["status"] == "private" else row.avatar_key or "",
                "is_private_mode": bool(row.is_private_mode),
                **states[row.id],
            }
            for row in rows
        ]
    )


@router.get("/group/members/{uid}/learning")
def learning(
    uid: int,
    after: str = "",
    kind: Literal["subject", "session", "task", "mistake"] | None = None,
    room_id: int | None = Query(default=None, gt=0),
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    require_room_scope(db, user, uid, room_id)
    return ok(shared_records(db, user, uid, after, kind))


@router.get("/group/members/{uid}/learning/changes")
def learning_changes(
    uid: int,
    since: int = Query(default=0, ge=0, le=9223372036854775807),
    room_id: int | None = Query(default=None, gt=0),
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    require_room_scope(db, user, uid, room_id)
    return ok(shared_changes(db, user, uid, since))


@router.post("/admin/group-members/{uid}")
@router.delete("/admin/group-members/{uid}")
def retired_membership(uid: int, user=Depends(get_admin)):
    raise ApiError(410, 41001, "旧全站共享小组已停用，请由用户凭房间邀请或申请加入好友房间")


class SiteHeartbeat(HeartbeatInput):
    device_id: str = Field(
        default="legacy", min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$"
    )
    room_id: int | None = Field(default=None, gt=0)
    position_epoch: int | None = Field(default=None, ge=0, le=2**53 - 1, strict=True)
    position_seq: int | None = Field(default=None, ge=1, le=2**53 - 1, strict=True)
    position_action: Literal["enter", "leave", "heartbeat", "resume"] = "heartbeat"
    previous_device_id: str | None = Field(
        default=None, min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$"
    )
    sharing_revision: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")

    @model_validator(mode="after")
    def check_position(self):
        fields = {
            "position_epoch",
            "position_seq",
            "position_action",
            "sharing_revision",
            "previous_device_id",
        }
        if not fields.intersection(self.model_fields_set):
            return self
        if (
            self.position_epoch is None
            or self.position_seq is None
            or "device_id" not in self.model_fields_set
        ):
            raise ValueError("请提供设备、位置版本和心跳序号")
        if (self.position_action == "resume") != bool(self.previous_device_id):
            raise ValueError("恢复共学需要原页面标识")
        if self.position_action == "resume" and (not self.room_id or self.status == "offline"):
            raise ValueError("只能恢复原房间的共学")
        if self.position_action == "enter":
            if not self.room_id or not self.sharing_revision or self.status == "offline":
                raise ValueError("进入共学需要当前房间与共享确认")
        elif self.sharing_revision or (self.position_action == "leave" and self.room_id):
            raise ValueError("离开或心跳不能申请进入房间")
        return self


@router.post("/group/presence")
def presence(body: SiteHeartbeat, user=Depends(get_current_user), db=Depends(get_db)):
    return ok(update_presence(db, user, body))


def require_room_scope(db, user, uid, room_id):
    if (
        room_id is not None
        and db.scalar(
            select(User.id).where(
                User.id == uid,
                User.id.in_(shared_user_ids(user.id, room_id)),
            )
        )
        is None
    ):
        raise ApiError(404, 40401, "该房间中没有可共享的成员")
