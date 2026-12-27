import json
from datetime import UTC, timedelta

from sqlalchemy import delete, select, update

from app.errors import ApiError
from app.models import DevicePresence, Room, RoomMember, RoomPresence
from app.time import utcnow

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
                # 后台保留共学位置，但不能盖过另一台仍在前台的设备。
                {"focusing": 3, "resting": 2, "away": 0}.get(d.status, 1),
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
                ((RoomMember.sharing_confirmed.is_(True)) | (Room.owner_id == uid)),
                Room.dissolved_at.is_(None),
            )
        ).all()
    )
    return [d for d in devices if d.room_id in valid]


def project_rooms(db, uid, cleared_room_id):
    p = primary(room_devices(db, uid, active_devices(db, uid)))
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
            row.status = p.status
            row.last_heartbeat_at = p.heartbeat_at


def detach_member(db, uid, rid):
    """End this membership's location without logging out the other devices."""
    db.execute(delete(RoomPresence).where(RoomPresence.user_id == uid, RoomPresence.room_id == rid))
    cleared = db.execute(
        update(DevicePresence)
        .where(DevicePresence.user_id == uid, DevicePresence.room_id == rid)
        .values(room_id=None)
    )
    if cleared.rowcount:
        project_rooms(db, uid, rid)


def update_presence(db, user, body):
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
    if rid:
        # Serialize the membership check with removal (room_write locks the room).
        room = db.get(Room, rid, with_for_update={"read": True, "key_share": True})
        member = db.scalar(
            select(RoomMember.id).where(
                RoomMember.user_id == user.id,
                RoomMember.room_id == rid,
                (
                    (RoomMember.sharing_confirmed.is_(True))
                    | (room.owner_id == user.id if room else False)
                ),
            )
        )
        if not room or room.dissolved_at or not member:
            rid = None
    if body.status == "offline":
        rid = None
    departed_room_id = None
    if device.room_id != rid:
        departed_room_id = device.room_id
        device.entered_at = now
    device.room_id = rid
    device.status = body.status
    device.heartbeat_at = now
    detail = body.model_dump(exclude={"device_id", "room_id"})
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
    project_rooms(db, user.id, cleared_room_id)
    db.commit()
    return {"status": body.status, "roomId": rid}


def member_states(db, viewer, owners, *, room_id=None):
    """Batch devices/memberships/rooms once, independent of member count."""
    ids = [owner.id for owner in owners]
    if not ids:
        return {}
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
            ((RoomMember.sharing_confirmed.is_(True)) | (Room.owner_id == RoomMember.user_id)),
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
        if room_id is not None and device.room_id != room_id:
            continue
        by_user[device.user_id].append(device)
    result = {}
    for owner in owners:
        if owner.is_private_mode and viewer.id != owner.id:
            result[owner.id] = {
                "status": "private",
                "statusText": "隐私中",
                "isOnline": None,
                "roomId": None,
                "roomName": None,
            }
            continue
        current = by_user[owner.id]
        p = primary(current)
        location = primary([d for d in current if d.room_id in valid[owner.id]])
        if not p:
            result[owner.id] = {
                "status": "offline",
                "statusText": "离线",
                "isOnline": False,
                "roomId": None,
                "roomName": None,
            }
            continue
        room = rooms.get(location.room_id) if location else None
        rid, name = None, None
        if room:
            if room.visibility == "public" or room.id in valid[viewer.id]:
                rid, name = room.id, room.name
            else:
                name = "私密自习室" if room.visibility == "private" else "其他自习室"
        label = {"focusing": "专注中", "resting": "休息中", "away": "暂离 · 后台"}.get(
            p.status, "在线"
        )
        if not room:
            label += " · 未在自习室"
        result[owner.id] = {
            "status": p.status,
            "statusText": label,
            "isOnline": True,
            "roomId": rid,
            "roomName": name,
        }
    return result


def member_state(db, viewer, owner):
    return member_states(db, viewer, [owner])[owner.id]
