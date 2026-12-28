"""双方同意后原子移交房主权限。期限由服务端提供。"""

import json

from sqlalchemy import func, select, update

from app.errors import ApiError
from app.models import Audit, Room, RoomMember, User
from app.models.room import RoomTransfer
from app.serializers import iso
from app.time import utcnow

from .room import _require_large_room_vip, room_write


def conflict():
    raise ApiError(409, 40901, "房主转让条件已改变")


def epoch(db, room):
    return (
        db.scalar(
            select(func.max(RoomTransfer.id)).where(
                RoomTransfer.room_id == room.id, RoomTransfer.accepted_at.is_not(None)
            )
        )
        or 0
    )


def members(db, room, giver, recipient):
    if giver == recipient or room.owner_id != giver:
        conflict()
    active = db.scalars(
        select(User.id)
        .where(User.id.in_((giver, recipient)), User.status == "active")
        .order_by(User.id)
        .with_for_update()
    ).all()
    if len(active) != 2:
        conflict()
    rows = db.scalars(
        select(RoomMember)
        .where(
            RoomMember.room_id == room.id,
            (RoomMember.role == "owner") | (RoomMember.user_id.in_((giver, recipient))),
        )
        .order_by(RoomMember.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    by_user = {m.user_id: m for m in rows}
    if (
        [m.user_id for m in rows if m.role == "owner"] != [giver]
        or recipient not in by_user
        or by_user[recipient].role != "member"
        or not by_user[recipient].sharing_confirmed
    ):
        conflict()
    return by_user[giver], by_user[recipient]


def pending(db, room):
    return db.scalar(
        select(RoomTransfer)
        .join(
            RoomMember,
            (RoomMember.id == RoomTransfer.member_id)
            & (RoomMember.room_id == RoomTransfer.room_id)
            & (RoomMember.user_id == RoomTransfer.recipient_id)
            & (RoomMember.joined_at == RoomTransfer.member_joined),
        )
        .where(
            RoomTransfer.room_id == room.id,
            RoomTransfer.giver_id == room.owner_id,
            RoomTransfer.accepted_at.is_(None),
            RoomTransfer.closed_at.is_(None),
            RoomTransfer.deadline > utcnow(),
            RoomMember.sharing_confirmed.is_(True),
        )
        .order_by(RoomTransfer.id.desc())
        .limit(1)
    )


def visible_transfer(db, room, actor):
    row = pending(db, room)
    if not row or actor.id not in (row.giver_id, row.recipient_id):
        return None
    return dict(
        id=row.id,
        revision=row.revision,
        giver_id=row.giver_id,
        recipient_id=row.recipient_id,
        deadline=iso(row.deadline),
    )


@room_write
def propose(db, actor, room, recipient_id, /, *, deadline):
    now = utcnow()
    if deadline is None or deadline.tzinfo is not None or deadline <= now:
        conflict()
    if room.owner_id != actor.id:
        raise ApiError(403, 40301, "仅当前房主可发起转让")
    if pending(db, room):
        raise ApiError(409, 40901, "已有待处理的转让，请先撤回或等待回应")
    _, member = members(db, room, actor.id, recipient_id)
    _require_large_room_vip(db.get(User, recipient_id), room.room_type, room.capacity)
    row = RoomTransfer(
        room_id=room.id,
        giver_id=actor.id,
        recipient_id=recipient_id,
        member_id=member.id,
        member_joined=member.joined_at,
        owner_epoch=epoch(db, room),
        revision=1,
        deadline=deadline,
        created_at=now,
    )
    db.add(row)
    db.flush()
    result = row.id
    db.commit()
    return result


@room_write
def accept(db, actor, room, request_id, /, *, revision):
    row = db.scalar(
        select(RoomTransfer)
        .where(RoomTransfer.room_id == room.id, RoomTransfer.id == request_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None or row.recipient_id != actor.id:
        raise ApiError(403, 40301, "仅承接人可确认")
    if (
        row.accepted_at
        or row.closed_at
        or revision != row.revision
        or row.owner_epoch != epoch(db, room)
    ):
        conflict()
    giver, recipient = members(db, room, row.giver_id, actor.id)
    _require_large_room_vip(actor, room.room_type, room.capacity)
    now = utcnow()
    if row.deadline <= now or (recipient.id, recipient.joined_at) != (
        row.member_id,
        row.member_joined,
    ):
        conflict()
    if (
        db.execute(
            update(Room)
            .where(Room.id == room.id, Room.owner_id == giver.user_id, Room.dissolved_at.is_(None))
            .values(owner_id=actor.id)
        ).rowcount
        != 1
    ):
        conflict()
    giver.role, recipient.role = "member", "owner"
    row.accepted_at, row.revision = now, revision + 1
    row.decision, row.closed_at = "accept", now
    for member, before in ((giver, "owner"), (recipient, "member")):
        db.add(
            Audit(
                actor_id=actor.id,
                user_id=member.user_id,
                action="room.transfer.accept",
                detail=json.dumps(
                    dict(room_id=room.id, request_id=row.id, before=before, after=member.role)
                ),
            )
        )
    db.commit()


@room_write
def close(db, actor, room, request_id, /, *, revision, decision):
    row = pending(db, room)
    if row is None or row.id != request_id or revision != row.revision:
        conflict()
    allowed = {"reject": row.recipient_id, "cancel": row.giver_id}
    if actor.id != allowed.get(decision):
        raise ApiError(403, 40301, "仅房主可以撤回，只有接收人可以拒绝")
    row.closed_at, row.decision = utcnow(), decision
    row.revision += 1
    db.commit()
