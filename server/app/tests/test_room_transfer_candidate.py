from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.database import Base
from app.errors import ApiError
from app.models import Audit, Room, RoomMember, User
from app.models.room import RoomTransfer
from app.services import room_transfer as transfer
from app.services.room import dissolve_room, kick_member, leave_room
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
        db,
        users[0],
        room,
        users[1].id,
        expected_revision=0,
        deadline=utcnow() + timedelta(minutes=1),
    )["id"]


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
            transfer.respond(db, actor, room, r, action="accept", revision=revision)
    transfer.respond(db, u[1], room, r, action="accept", revision=1)
    with pytest.raises(ApiError):
        transfer.respond(db, u[1], room, r, action="accept", revision=1)
    assert snapshot(db, room.id) == (u[1].id, [u[1].id], [(u[1].id, u[0].id), (u[1].id, u[1].id)])


@pytest.mark.parametrize(
    "cause",
    [
        "left",
        "kicked",
        "dissolved",
        "disabled",
        "expired",
        "rollback",
        "missing_deadline",
        "owner_roundtrip",
    ],
)
def test_fail_closed(state, cause):
    db, room, u = state
    if cause == "missing_deadline":
        with pytest.raises(ApiError):
            transfer.propose(db, u[0], room, u[1].id, expected_revision=0, deadline=None)
        assert not db.scalars(select(RoomTransfer)).all()
        return
    r = offer(db, room, u)
    if cause == "owner_roundtrip":
        transfer.respond(db, u[0], room, r, action="cancel", revision=1)

        def switch(a, b):
            req = transfer.propose(
                db,
                a,
                room,
                b.id,
                expected_revision=transfer.latest(db, room).id,
                deadline=utcnow() + timedelta(minutes=5),
            )["id"]
            transfer.respond(db, b, room, req, action="accept", revision=1)

        switch(u[0], u[2])
        switch(u[2], u[0])
    if cause == "left":
        leave_room(db, u[1], room)
        db.add(RoomMember(room_id=room.id, user_id=u[1].id, role="member", sharing_confirmed=True))
        db.commit()
    if cause == "kicked":
        kick_member(db, u[0], room, u[1].id)
        assert db.get(RoomTransfer, r).state == "cancelled"
    if cause == "dissolved":
        dissolve_room(db, u[0], room)
        assert db.get(RoomTransfer, r).state == "cancelled"
    if cause == "disabled":
        u[0].status = "banned"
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
            transfer.respond(db, u[1], room, r, action="accept", revision=1)
    finally:
        if cause == "rollback":
            event.remove(Audit, "before_insert", fail_audit)
    assert snapshot(db, room.id) == before
    assert db.get(RoomTransfer, r).accepted_at is None


def test_downgrade_keeps_transfer_history(tmp_path, monkeypatch):
    from alembic.config import Config
    from sqlalchemy import text

    from alembic import command

    root = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "migration.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(config, "c2a5417fe9d6")
    command.downgrade(config, "d2b619a4ef83")
    command.upgrade(config, "c2a5417fe9d6")
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text("""INSERT INTO room_transfers
              (room_id, giver_id, recipient_id, member_id, member_joined, owner_epoch,
               state, revision, deadline, created_at)
              VALUES (1,1,2,2,CURRENT_TIMESTAMP,0,'cancelled',2,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)""")
            )
        with pytest.raises(RuntimeError, match="retain schema"):
            command.downgrade(config, "d2b619a4ef83")
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT state FROM room_transfers")) == "cancelled"
            assert conn.scalar(text("SELECT version_num FROM alembic_version")) == "c2a5417fe9d6"
    finally:
        engine.dispose()
