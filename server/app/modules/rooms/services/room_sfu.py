"""LiveKit SFU 接入：只签发短期房间令牌，媒体流不经过研时后端。"""

import json
import time

import jwt

from app.errors import ApiError
from app.modules.rooms.services.room import get_room, require_member


def sfu_ready(settings):
    return bool(
        settings
        and settings.room_sfu_enabled
        and settings.room_sfu_url
        and settings.room_sfu_api_key
        and settings.room_sfu_api_secret
    )


def room_name(room_id):
    return f"yanshi-room-{room_id}"


def issue_token(db, user, room_id):
    """为已加入房间的成员签发 LiveKit token。

    `sub` 使用用户 id，LiveKit 以它为参与者标识；昵称放在 `name`，
    房间名由服务端决定，前端不能自行拼接其他房间。
    """
    settings = db.info.get("settings")
    room = get_room(db, room_id)
    if room.room_type != "av_room" or room.media_mode != "sfu":
        raise ApiError(400, 40001, "该房间不是 SFU 音视频房")
    if not sfu_ready(settings):
        raise ApiError(403, 40310, "SFU服务尚未部署")
    require_member(db, user, room)
    ttl = max(60, min(6 * 3600, int(settings.room_sfu_token_ttl or 3600)))
    now = int(time.time())
    claims = {
        "iss": settings.room_sfu_api_key,
        "sub": str(user.id),
        "name": (user.nickname or f"用户{user.id}")[:64],
        "iat": now,
        "nbf": now - 5,
        "exp": now + ttl,
        "metadata": json.dumps(
            {"user_id": user.id, "room_id": room.id, "room_type": room.room_type},
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        "video": {
            "room": room_name(room.id),
            "roomJoin": True,
            "canPublish": True,
            "canSubscribe": True,
            "canPublishData": True,
            "canPublishSources": ["camera", "microphone", "screen_share"],
        },
    }
    token = jwt.encode(claims, settings.room_sfu_api_secret, algorithm="HS256")
    return {
        "url": settings.room_sfu_url.rstrip("/"),
        "token": token,
        "room": room_name(room.id),
        "expires_in": ttl,
        "max_participants": room.capacity,
    }
