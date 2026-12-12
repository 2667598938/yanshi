"""Unrouted candidate. Trusted caller must supply its configured UTC deadline."""

import json

from sqlalchemy import func, select, update

from ..errors import ApiError
from ..models import Audit, Room, RoomMember, User
from ..models.room import RoomTransfer
from ..time import utcnow
from .room import room_write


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


@room_write
def propose(db, actor, room, recipient_id, /, *, deadline):
    now = utcnow()
    if deadline is None or deadline.tzinfo is not None or deadline <= now:
        conflict()
    _, member = members(db, room, actor.id, recipient_id)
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
    if row.accepted_at or revision != row.revision or row.owner_epoch != epoch(db, room):
        conflict()
    giver, recipient = members(db, room, row.giver_id, actor.id)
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
