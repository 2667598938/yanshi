"""兼容旧自习室入口（deprecated）：仅解析当前用户已加入的房间，状态同步、无视频。

正式接口为 `/api/v1/rooms/{id}`（见 routers/rooms.py）；本模块只为旧客户端保留，
新前端已按 id 分流到新接口。待旧客户端下线后整体删除，避免同一业务维护两套实现。
"""

from typing import Literal

from fastapi import APIRouter, Depends, Request

from ..deps import get_current_user, get_db
from ..errors import ApiError, ok
from ..models import User
from ..schemas.room import GoalInput, HeartbeatInput, MessageInput
from ..services import room as room_service

router = APIRouter(prefix="/api/v1/room", tags=["room"])


@router.get("", deprecated=True)
def get_room(db=Depends(get_db), user: User = Depends(get_current_user)):
    return ok(room_service.room_state(db, user))


@router.get("/ranking", deprecated=True)
def get_ranking(
    range: Literal["today", "week", "all"] = "today",
    db=Depends(get_db),
    user: User = Depends(get_current_user),
):
    state = room_service.room_state(db, user)
    return ok(
        {
            "range": range,
            "items": state["ranking"][range],
            "nicknames": {m["user_id"]: m["nickname"] for m in state["members"]},
        }
    )


@router.post("/heartbeat", deprecated=True)
def heartbeat(
    body: HeartbeatInput,
    request: Request,
    db=Depends(get_db),
    user: User = Depends(get_current_user),
):
    request.app.state.transient.limit(f"room-hb:{user.id}", 60, 60)
    return ok(room_service.heartbeat(db, user, body))


@router.post("/messages", deprecated=True)
def post_message(
    body: MessageInput,
    request: Request,
    db=Depends(get_db),
    user: User = Depends(get_current_user),
):
    request.app.state.transient.limit(f"room-msg:{user.id}", 20, 60)
    content = body.content.strip()
    if not content:
        raise ApiError(400, 40001, "留言不能为空")
    return ok(room_service.add_message(db, user, content))


@router.delete("/messages/{message_id}", deprecated=True)
def remove_message(message_id: int, db=Depends(get_db), user: User = Depends(get_current_user)):
    return ok(room_service.delete_message(db, user, message_id, user.role == "admin"))


@router.put("/goal", deprecated=True)
def set_goal(body: GoalInput, db=Depends(get_db), user: User = Depends(get_current_user)):
    return ok(room_service.upsert_goal(db, user, body))
