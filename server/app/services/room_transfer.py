"""Room ownership offers. All transitions serialize on the room before reading the offer."""

import json

from sqlalchemy import func, select, update

from ..errors import ApiError
from ..models import Audit, Room, RoomMember, User
from ..models.room import RoomTransfer
from ..serializers import iso
from ..time import utcnow
from . import room_sharing
from .messages import create_message
from .room import _new_room_code, _require_large_room_vip, guard_room_type, room_write


def conflict():
    raise ApiError(409, 40901, "转让条件已改变，请刷新房间后重试")


def epoch(db, room):
    return (
        db.scalar(
            select(func.max(RoomTransfer.id)).where(
                RoomTransfer.room_id == room.id, RoomTransfer.accepted_at.is_not(None)
            )
        )
        or 0
    )


def latest(db, room):
    return db.scalar(
        select(RoomTransfer)
        .where(RoomTransfer.room_id == room.id)
        .order_by(RoomTransfer.id.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )


def projection(db, actor, room):
    row = latest(db, room)
    data = {}
    if actor.id == room.owner_id:
        # Even a withdrawn offer invalidates the previous proposal form in another tab.
        data["transfer_revision"] = row.id if row else 0
    if (
        row
        and row.state == "pending"
        and row.deadline > utcnow()
        and row.giver_id == room.owner_id
        and actor.id in (row.giver_id, row.recipient_id)
    ):
        data["transfer"] = dict(
            id=row.id,
            giver_id=row.giver_id,
            recipient_id=row.recipient_id,
            revision=row.revision,
            deadline=iso(row.deadline),
        )
    return data


def members(db, room, giver, recipient):
    if giver == recipient or room.owner_id != giver:
        conflict()
    users = {
        user.id: user
        for user in db.scalars(
            select(User)
            .where(User.id.in_((giver, recipient)), User.status == "active")
            .order_by(User.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }
    if len(users) != 2:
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
        or not room_sharing.confirmed(by_user[recipient])
        or not room_sharing.confirmed(by_user[giver])
    ):
        conflict()
    guard_room_type(db, users[recipient], room)
    _require_large_room_vip(users[recipient], room.room_type, room.capacity)
    return by_user[giver], by_user[recipient]


@room_write
def propose(db, actor, room, recipient_id, /, *, deadline, expected_revision):
    if room.owner_id != actor.id:
        raise ApiError(403, 40301, "只有房主可以发起转让")
    previous = latest(db, room)
    if expected_revision != (previous.id if previous else 0):
        conflict()
    _, member = members(db, room, actor.id, recipient_id)
    now = utcnow()
    if deadline is None or deadline.tzinfo is not None or deadline <= now:
        conflict()
    if previous and previous.state == "pending":
        if previous.deadline > now:
            raise ApiError(409, 40901, "已有转让等待确认，请先撤回")
        previous.state = "expired"
        previous.revision += 1
    row = RoomTransfer(
        room_id=room.id,
        giver_id=actor.id,
        recipient_id=recipient_id,
        member_id=member.id,
        member_joined=member.joined_at,
        owner_epoch=epoch(db, room),
        state="pending",
        revision=1,
        deadline=deadline,
        created_at=now,
    )
    db.add(row)
    db.flush()
    create_message(
        db,
        db.get(User, recipient_id),
        "apply",
        "房主转让邀请",
        f"「{room.name}」的房主邀请你接任，请进入房间查看最新状态。",
        link=f"/rooms/{room.id}",
        dedupe_key=f"room.transfer.request:{row.id}",
    )
    result = dict(id=row.id, state=row.state, revision=row.revision, deadline=iso(deadline))
    db.commit()
    return result


def _accept(db, actor, room, row):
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
            .values(owner_id=actor.id, code=_new_room_code(db))
        ).rowcount
        != 1
    ):
        conflict()
    giver.role, recipient.role = "member", "owner"
    row.accepted_at = now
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
    create_message(
        db,
        db.get(User, giver.user_id),
        "apply",
        "房主已转让",
        f"「{room.name}」的新房主已接受转让，你仍是房间成员。",
        link=f"/rooms/{room.id}",
        dedupe_key=f"room.transfer.accept:{row.id}",
    )


@room_write
def respond(db, actor, room, request_id, /, *, action, revision):
    row = latest(db, room)
    if not row or row.id != request_id:
        conflict()
    if actor.id != (row.giver_id if action == "cancel" else row.recipient_id):
        raise ApiError(403, 40301, "无权处理这次转让")
    if (
        row.state != "pending"
        or revision != row.revision
        or row.deadline <= utcnow()
        or row.giver_id != room.owner_id
        or row.owner_epoch != epoch(db, room)
    ):
        conflict()
    if action == "accept":
        _accept(db, actor, room, row)
        row.state = "accepted"
    elif action == "decline":
        row.state = "declined"
    elif action == "cancel":
        row.state = "cancelled"
    else:
        conflict()
    row.revision += 1
    result = dict(
        id=row.id, state=row.state, revision=row.revision, accepted_at=iso(row.accepted_at)
    )
    db.commit()
    return result
