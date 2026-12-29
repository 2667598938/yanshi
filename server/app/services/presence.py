import json
from datetime import UTC, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import aliased

from ..database import begin_development_transaction
from ..errors import ApiError
from ..models import DevicePresence, Room, RoomMember, RoomPosition, RoomPresence, User
from ..time import utcnow
from . import room_sharing
from .session_security import require_active_sid
from .transient import digest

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


def lock_presence(db, user):
    if (
        db.get_bind().dialect.name == "sqlite"
        and not db.connection().connection.driver_connection.in_transaction
    ):
        begin_development_transaction(db)
    version = user.token_version
    db.refresh(user, with_for_update=True)
    # Logout can finish after authentication but before the heartbeat takes
    # the account lock. Re-check the original login while holding that lock.
    if user.token_version != version or user.status != "active":
        raise ApiError(401, 40101, "请重新登录")
    require_active_sid(db, db.info.get("login_sid"))


def _belongs_to_login(device, login_digest):
    return device is not None and json.loads(device.detail).get("login_digest") == login_digest


def end_login_presence(db, uid, sid, *, legacy_refresh):
    """End the revoked login's visits while holding the same account lock as a heartbeat."""
    devices = db.scalars(select(DevicePresence).where(DevicePresence.user_id == uid)).all()
    if not devices:
        # Pre-device clients only reported room heartbeats.
        if legacy_refresh:
            db.execute(
                update(RoomPresence)
                .where(RoomPresence.user_id == uid)
                .values(status="offline", focus_started_at=None)
            )
        return
    if not sid:
        return
    login_digest = digest(sid)
    ended = [device for device in devices if _belongs_to_login(device, login_digest)]
    if not ended:
        return
    position = db.get(RoomPosition, uid, with_for_update=True)
    rooms = {device.room_id for device in ended if device.room_id}
    if position and position.room_id and any(d.device_id == position.device_id for d in ended):
        rooms.add(position.room_id)
        invalidate_position(db, position.room_id, uid)
    for device in ended:
        device.status = "offline"
        device.room_id = None
        device.detail = "{}"
    if rooms:
        db.execute(
            update(RoomPresence)
            .where(RoomPresence.user_id == uid, RoomPresence.room_id.in_(rooms))
            .values(
                status="offline",
                focus_started_at=None,
                task_client_id="",
                subject_client_id="",
                subject_name="",
                activity_type="",
                mode="",
            )
        )
        if not position:
            project_rooms(db, uid, None)


def invalidate_position(db, room_id, uid=None):
    stmt = update(RoomPosition).where(RoomPosition.room_id == room_id)
    if uid is not None:
        stmt = stmt.where(RoomPosition.user_id == uid)
    db.execute(stmt.values(room_id=None, device_id=None, epoch=RoomPosition.epoch + 1, last_seq=0))


def _position_reply(db, body, position, accepted):
    current = None
    controls = False
    if position and position.room_id:
        # Keep the epoch after timeout, but never advertise a stale mirror.
        row = db.execute(
            select(Room, DevicePresence)
            .join(DevicePresence, DevicePresence.room_id == Room.id)
            .join(RoomMember, RoomMember.room_id == Room.id)
            .where(
                Room.id == position.room_id,
                Room.dissolved_at.is_(None),
                RoomMember.user_id == position.user_id,
                RoomMember.sharing_confirmed.is_(True),
                RoomMember.share_revision != "",
                DevicePresence.user_id == position.user_id,
                DevicePresence.device_id == position.device_id,
                DevicePresence.status != "offline",
                DevicePresence.heartbeat_at >= utcnow() - timedelta(seconds=WINDOW),
            )
        ).first()
        if row:
            room, device = row
            current = {"id": room.id, "name": room.name}
            controls = position.device_id == body.device_id and _belongs_to_login(
                device, digest(db.info["login_sid"])
            )
    return {
        "status": body.status,
        "roomId": current["id"] if controls else None,
        "positionEpoch": position.epoch if position else 0,
        "positionAccepted": accepted,
        "currentRoom": current,
    }


def _accept_position(db, user, body, position, rid, member, now):
    """Only a fresh explicit action may change the controller or room."""
    if body.position_epoch != (position.epoch if position else 0):
        return False
    login_digest = digest(db.info["login_sid"])
    controls = (
        position
        and position.device_id == body.device_id
        and _belongs_to_login(db.get(DevicePresence, (user.id, body.device_id)), login_digest)
    )
    if controls and body.position_seq <= position.last_seq:
        return False
    if body.position_action in ("enter", "resume"):
        if not rid:
            return False
        if body.position_action == "resume":
            if (
                not position
                or position.room_id != rid
                or position.device_id != body.previous_device_id
            ):
                return False
            previous = db.get(DevicePresence, (user.id, position.device_id))
            if not _belongs_to_login(
                previous, login_digest
            ) or previous.heartbeat_at < now - timedelta(seconds=WINDOW):
                return False
            if previous.device_id != body.device_id:
                db.delete(previous)
        elif room_sharing.settings(member, now)["revision"] != body.sharing_revision:
            return False
        # Discard all old room sources, including the same room on a different
        # device. No future focus sample may bridge a change of controller.
        db.execute(
            update(DevicePresence)
            .where(DevicePresence.user_id == user.id, DevicePresence.room_id.is_not(None))
            .values(room_id=None, detail="{}")
        )
        if position is None:
            position = RoomPosition(user_id=user.id, epoch=0)
            db.add(position)
        position.epoch += 1
        position.device_id = body.device_id
        position.room_id = rid
    elif body.position_action == "leave":
        if not controls:
            return False
        position.epoch += 1
        position.device_id = position.room_id = None
    elif not controls or (body.status != "offline" and rid != position.room_id):
        return False
    position.last_seq = body.position_seq
    return position


def update_presence(db, user, body):
    # Serialize competing devices before projecting the authoritative room.
    rid = body.room_id
    # Match the room -> account -> membership -> position order used by removal.
    room = db.get(Room, rid, with_for_update={"read": True}) if rid else None
    lock_presence(db, user)
    now = utcnow()
    member = None
    if rid:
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
    position = db.get(RoomPosition, user.id, with_for_update=True)
    if body.position_epoch is None and position:
        # Once upgraded, legacy clients cannot replay an unversioned room visit.
        return {"status": body.status, "roomId": None}
    if body.position_epoch is not None:
        accepted = _accept_position(db, user, body, position, rid, member, now)
        if not accepted:
            return _position_reply(db, body, position, False)
        position = accepted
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
    detail = body.model_dump(
        exclude={
            "device_id",
            "previous_device_id",
            "room_id",
            "sharing_revision",
            "position_action",
            "position_epoch",
            "position_seq",
        }
    )
    detail["login_digest"] = digest(db.info["login_sid"])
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
        room_sharing.record_interval(
            db, member, body.focus_session_id, start, now, elapsed, body.focus_elapsed_sec
        )
    result = (
        _position_reply(db, body, position, True)
        if position
        else {"status": body.status, "roomId": rid}
    )
    db.commit()
    return result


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


def visible_room_presences(viewer_id, now):
    """Use the exact same live room for the visit and both sides of consent."""
    viewer = aliased(RoomMember)
    return (
        select(RoomPresence.user_id, RoomPresence.room_id, Room.name, RoomPresence.status)
        .select_from(RoomPresence)
        .join(Room, Room.id == RoomPresence.room_id)
        .join(User, User.id == RoomPresence.user_id)
        .join(RoomMember, (RoomMember.room_id == Room.id) & (RoomMember.user_id == User.id))
        .join(viewer, (viewer.room_id == Room.id) & (viewer.user_id == viewer_id))
        .where(
            Room.dissolved_at.is_(None),
            User.status == "active",
            RoomPresence.status != "offline",
            RoomPresence.last_heartbeat_at >= now - timedelta(seconds=WINDOW),
            (User.id == viewer_id)
            | (
                User.is_private_mode.is_(False)
                & RoomMember.sharing_confirmed.is_(True)
                & (RoomMember.share_revision != "")
                & viewer.sharing_confirmed.is_(True)
                & (viewer.share_revision != "")
            ),
        )
    )


def member_states(db, viewer, owners, room_scope=None):
    """Read the projected visit once, independent of member count."""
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
    # Never elect another primary from the subset of devices visible to the viewer.
    # A legacy client has no device rows. Otherwise require a live source in this room.
    now = utcnow()
    devices = select(DevicePresence.user_id).where(DevicePresence.user_id == RoomPresence.user_id)
    live = devices.where(
        DevicePresence.room_id == RoomPresence.room_id,
        DevicePresence.status != "offline",
        DevicePresence.heartbeat_at >= now - timedelta(seconds=WINDOW),
    )
    visible = visible_room_presences(viewer.id, now).where(
        RoomPresence.user_id.in_(ids), ~devices.exists() | live.exists()
    )
    visits = {}
    for uid, rid, name, status in db.execute(
        visible.order_by(RoomPresence.last_heartbeat_at.desc(), RoomPresence.id.desc())
    ):
        if uid not in visits:
            visits[uid] = _member_card(status, rid, name)
    result = {}
    for owner in owners:
        if owner.is_private_mode and viewer.id != owner.id:
            result[owner.id] = _member_card("private")
        elif owner.id in visits:
            result[owner.id] = visits[owner.id]
        elif owner.id == viewer.id:
            device = primary(active_devices(db, owner.id))
            result[owner.id] = _member_card(device.status if device else "offline")
        else:
            result[owner.id] = _member_card("unknown")
    return result


def member_state(db, viewer, owner):
    return member_states(db, viewer, [owner])[owner.id]
