from datetime import timedelta

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.database import Base
from app.errors import ApiError
from app.models import Audit, Room, RoomMember, User
from app.models.room import RoomTransfer
from app.modules.rooms.services import room_transfer as transfer
from app.modules.rooms.services.room import leave_room
from app.time import utcnow


@pytest.fixture
def state(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/rooms.db")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        users = [
            User(email=f"{i}@example.invalid", nickname=str(i), password_hash="fixture")
            for i in range(3)
        ]
        db.add_all(users)
        db.flush()
        room = Room(code="sample", name="fixture", owner_id=users[0].id)
        db.add(room)
        db.flush()
        db.add_all(
            [
                RoomMember(
                    room_id=room.id,
                    user_id=u.id,
                    role="member" if i else "owner",
                    sharing_confirmed=True,
                )
                for i, u in enumerate(users)
            ]
        )
        db.commit()
        yield db, room, users
    engine.dispose()


def offer(db, room, users):
    return transfer.propose(
        db, users[0], room, users[1].id, deadline=utcnow() + timedelta(minutes=1)
    )


def snapshot(db, rid):
    with Session(db.get_bind()) as fresh:
        return (
            fresh.get(Room, rid).owner_id,
            fresh.scalars(
                select(RoomMember.user_id).where(
                    RoomMember.room_id == rid, RoomMember.role == "owner"
                )
            ).all(),
            [(r.actor_id, r.user_id) for r in fresh.scalars(select(Audit).order_by(Audit.id))],
        )


def test_accept(state):
    db, room, u = state
    r = offer(db, room, u)
    assert snapshot(db, room.id) == (u[0].id, [u[0].id], [])
    for actor, revision in [(u[0], 1), (u[2], 1), (u[1], 2)]:
        with pytest.raises(ApiError):
            transfer.accept(db, actor, room, r, revision=revision)
    transfer.accept(db, u[1], room, r, revision=1)
    with pytest.raises(ApiError):
        transfer.accept(db, u[1], room, r, revision=1)
    assert snapshot(db, room.id) == (u[1].id, [u[1].id], [(u[1].id, u[0].id), (u[1].id, u[1].id)])


@pytest.mark.parametrize(
    "cause", ["left", "expired", "rollback", "missing_deadline", "owner_roundtrip"]
)
def test_fail_closed(state, cause):
    db, room, u = state
    if cause == "missing_deadline":
        with pytest.raises(ApiError):
            transfer.propose(db, u[0], room, u[1].id, deadline=None)
        assert not db.scalars(select(RoomTransfer)).all()
        return
    r = offer(db, room, u)
    if cause == "owner_roundtrip":

        def switch(a, b):
            req = transfer.propose(db, a, room, b.id, deadline=utcnow() + timedelta(minutes=5))
            transfer.accept(db, b, room, req, revision=1)

        # Simulate a legacy proposal still outstanding after two valid transfers.
        db.get(RoomTransfer, r).deadline = utcnow() - timedelta(minutes=1)
        db.commit()
        switch(u[0], u[2])
        switch(u[2], u[0])
        db.get(RoomTransfer, r).deadline = utcnow() + timedelta(minutes=1)
        db.commit()
    if cause == "left":
        leave_room(db, u[1], room)
        db.add(RoomMember(room_id=room.id, user_id=u[1].id, role="member", sharing_confirmed=True))
        db.commit()
    if cause == "expired":
        db.get(RoomTransfer, r).deadline = utcnow() - timedelta(seconds=1)
        db.commit()

    def fail_audit(*args):
        raise RuntimeError("synthetic audit write failed")

    if cause == "rollback":
        event.listen(Audit, "before_insert", fail_audit)
    before = snapshot(db, room.id)
    try:
        with pytest.raises(RuntimeError if cause == "rollback" else ApiError):
            transfer.accept(db, u[1], room, r, revision=1)
    finally:
        if cause == "rollback":
            event.remove(Audit, "before_insert", fail_audit)
    assert snapshot(db, room.id) == before
    assert db.get(RoomTransfer, r).accepted_at is None
