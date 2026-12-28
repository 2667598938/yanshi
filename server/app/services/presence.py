import json
from datetime import UTC, timedelta

from sqlalchemy import delete, select

from ..errors import ApiError
from ..models import DevicePresence, Room, RoomMember, RoomPresence
from ..time import utcnow
from . import room_sharing

WINDOW = 90


def active_devices(db, uid):
    return db.scalars(
        select(DevicePresence).where(
            DevicePresence.user_id == uid,
            DevicePresence.status != "offline",
            DevicePresence.heartbeat_at >= utcnow() - timedelta(seconds=WINDOW),
        )
    ).all()


def primary(devices):
    return (
        max(
            devices,
            key=lambda d: (
                {"focusing": 3, "resting": 2}.get(d.status, 1),
                bool(d.room_id),
                d.entered_at,
                d.heartbeat_at,
            ),
        )
        if devices
        else None
    )


def room_devices(db, uid, devices):
    valid = set(
        db.scalars(
            select(Room.id)
            .join(RoomMember, RoomMember.room_id == Room.id)
            .where(
                RoomMember.user_id == uid,
                RoomMember.sharing_confirmed.is_(True),
                RoomMember.share_revision != "",
                Room.dissolved_at.is_(None),
            )
        ).all()
    )
    return [d for d in devices if d.room_id in valid]


def interrupt_ranking(devices):
    """A later heartbeat cannot bridge time spent private or on another device."""
    for device in devices:
        detail = json.loads(device.detail)
        if detail.pop("rank_revision", None) is not None:
            device.detail = json.dumps(detail, ensure_ascii=False)


def project_rooms(db, uid, cleared_room_id):
    devices = active_devices(db, uid)
    p = primary(room_devices(db, uid, devices))
    interrupt_ranking(d for d in devices if d is not p)
    rid = p.room_id if p else None
    rows = db.scalars(select(RoomPresence).where(RoomPresence.user_id == uid)).all()
    row = next((r for r in rows if r.room_id == rid), None)
    if rid and not row:
        row = RoomPresence(room_id=rid, user_id=uid)
        db.add(row)
        rows.append(row)
    cutoff = utcnow() - timedelta(seconds=WINDOW)
    for row in rows:
        if row.room_id != rid:
            # Keep expired heartbeats when another device still reports this room.
            if row.room_id == cleared_room_id or (p and row.last_heartbeat_at >= cutoff):
                row.status = "offline"
                row.focus_started_at = None
        else:
            values = json.loads(p.detail)
            for key in [
                "subject_client_id",
                "subject_name",
                "activity_type",
                "mode",
                "focus_started_at",
            ]:
                setattr(row, key, values.get(key))
            row.task_client_id = values.get("task_client_id", "") if p.status == "focusing" else ""
            row.status = p.status
            row.last_heartbeat_at = p.heartbeat_at
    return p


def update_presence(db, user, body):
    # Serialize competing devices before projecting the authoritative room.
    db.refresh(user, with_for_update=True)
    now = utcnow()
    db.execute(
        delete(DevicePresence).where(
            DevicePresence.user_id == user.id,
            DevicePresence.heartbeat_at < now - timedelta(days=1),
        )
    )
    device = db.get(DevicePresence, (user.id, body.device_id))
    if not device:
        count = len(
            db.scalars(select(DevicePresence).where(DevicePresence.user_id == user.id)).all()
        )
        if count >= 50:
            raise ApiError(429, 42901, "活动设备过多，请稍后重试")
        device = DevicePresence(user_id=user.id, device_id=body.device_id, entered_at=now)
        db.add(device)
    rid = body.room_id
    member = None
    if rid:
        room = db.get(Room, rid)
        member = db.scalar(
            select(RoomMember)
            .where(
                RoomMember.user_id == user.id,
                RoomMember.room_id == rid,
                RoomMember.sharing_confirmed.is_(True),
                RoomMember.share_revision != "",
            )
            .with_for_update()
        )
        if not room or room.dissolved_at or not member:
            rid = None
    if body.status == "offline":
        rid = None
    previous = None
    ranking = bool(
        rid
        and not user.is_private_mode
        and body.status == "focusing"
        and body.focus_session_id
        and body.focus_elapsed_sec is not None
        and "ranking" in room_sharing.options(member, now).get("fields", [])
    )
    if ranking and device.room_id == rid and device.status == "focusing":
        prior = json.loads(device.detail)
        if (
            prior.get("rank_revision") == member.share_revision
            and prior.get("focus_session_id") == body.focus_session_id
            and 0 < (now - device.heartbeat_at).total_seconds() <= WINDOW
            and primary(room_devices(db, user.id, active_devices(db, user.id))) is device
        ):
            previous = device.heartbeat_at, body.focus_elapsed_sec - prior["focus_elapsed_sec"]
    departed_room_id = None
    if device.room_id != rid:
        departed_room_id = device.room_id
        device.entered_at = now
    device.room_id = rid
    device.status = body.status
    device.heartbeat_at = now
    detail = body.model_dump(exclude={"device_id", "room_id"})
    if ranking:
        detail["rank_revision"] = member.share_revision
    if body.status != "focusing":
        detail["focus_started_at"] = None
    elif body.focus_elapsed_sec is not None:
        # Project an effective clock anchor, excluding all pauses. Never use it
        # to create or update a historical learning record.
        detail["focus_started_at"] = (
            int(now.replace(tzinfo=UTC).timestamp() * 1000) - body.focus_elapsed_sec * 1000
        )
    device.detail = json.dumps(detail, ensure_ascii=False)
    db.flush()
    cleared_room_id = None
    if departed_room_id is not None:
        # A device explicitly left, but other devices may still be unconfirmed.
        remaining_device = db.scalar(
            select(DevicePresence.device_id)
            .where(
                DevicePresence.user_id == user.id,
                DevicePresence.room_id == departed_room_id,
                DevicePresence.status != "offline",
            )
            .limit(1)
        )
        if remaining_device is None:
            cleared_room_id = departed_room_id
    selected = project_rooms(db, user.id, cleared_room_id)
    if previous and selected is device:
        start, elapsed = previous
        room_sharing.record_interval(db, member, body.focus_session_id, start, now, elapsed)
    db.commit()
    return {"status": body.status, "roomId": rid}


def room_presence_status(row, now):
    """Use the same heartbeat window for the room and its member cards."""
    if row is None:
        return "unknown", False
    if row.status == "offline":
        return "offline", False
    if (now - row.last_heartbeat_at).total_seconds() > WINDOW:
        return "stale", False
    return row.status, True


def _member_card(status, room_id=None, room_name=None):
    labels = {
        "private": "隐私中",
        "unknown": "待确认",
        "stale": "待确认",
        "offline": "离线",
        "focusing": "专注中",
        "resting": "休息中",
        "away": "暂离 · 后台",
    }
    online = None if status in {"private", "unknown", "stale"} else status != "offline"
    label = labels.get(status, "在线")
    if online and room_name is None:
        label += " · 未在自习室"
    return {
        "status": status,
        "statusText": label,
        "isOnline": online,
        "roomId": room_id if online else None,
        "roomName": room_name if online else None,
    }


def member_states(db, viewer, owners, room_scope=None):
    """Batch devices/memberships/rooms once, independent of member count."""
    ids = [owner.id for owner in owners]
    if not ids:
        return {}
    if room_scope is not None:
        # A scoped list cannot infer this room's status from a different device or room.
        presences = {
            row.user_id: row
            for row in db.scalars(
                select(RoomPresence).where(
                    RoomPresence.room_id == room_scope.id, RoomPresence.user_id.in_(ids)
                )
            )
        }
        now = utcnow()
        result = {}
        for owner in owners:
            if owner.is_private_mode and viewer.id != owner.id:
                result[owner.id] = _member_card("private")
                continue
            status, _ = room_presence_status(presences.get(owner.id), now)
            result[owner.id] = _member_card(status, room_scope.id, room_scope.name)
        return result
    devices = db.scalars(
        select(DevicePresence).where(
            DevicePresence.user_id.in_(ids),
            DevicePresence.status != "offline",
            DevicePresence.heartbeat_at >= utcnow() - timedelta(seconds=WINDOW),
        )
    ).all()
    memberships = db.execute(
        select(RoomMember.user_id, RoomMember.room_id)
        .join(Room)
        .where(
            RoomMember.user_id.in_(set(ids) | {viewer.id}),
            RoomMember.sharing_confirmed.is_(True),
            RoomMember.share_revision != "",
            Room.dissolved_at.is_(None),
        )
    ).all()
    valid = {uid: set() for uid in set(ids) | {viewer.id}}
    for uid, rid in memberships:
        valid[uid].add(rid)
    rooms = {
        room.id: room
        for room in db.scalars(
            select(Room).where(Room.id.in_({rid for _, rid in memberships}))
        ).all()
    }
    by_user = {uid: [] for uid in ids}
    for device in devices:
        by_user[device.user_id].append(device)
    result = {}
    for owner in owners:
        if owner.is_private_mode and viewer.id != owner.id:
            result[owner.id] = _member_card("private")
            continue
        current = by_user[owner.id]
        if owner.id != viewer.id:
            current = [d for d in current if d.room_id in valid[viewer.id] & valid[owner.id]]
            if not current:
                result[owner.id] = _member_card("unknown")
                continue
        p = primary(current)
        location = primary([d for d in current if d.room_id in valid[owner.id]])
        if not p:
            result[owner.id] = _member_card("offline")
            continue
        room = rooms.get(location.room_id) if location else None
        rid, name = None, None
        if room:
            if room.visibility == "public" or room.id in valid[viewer.id]:
                rid, name = room.id, room.name
            else:
                name = "私密自习室" if room.visibility == "private" else "其他自习室"
        result[owner.id] = _member_card(p.status, rid, name)
    return result


def member_state(db, viewer, owner):
    return member_states(db, viewer, [owner])[owner.id]
