"""SOC-D05. A room is the audience, never a blanket grant of study history."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from typing import Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import select, update
from sqlalchemy.orm import aliased

from app.deps import audit
from app.errors import ApiError
from app.models import LearningRecord, Room, RoomMember, User
from app.time import utcnow

FieldName = Literal[
    "task_title",
    "task_progress",
    "subject",
    "session_time",
    "live_subject",
    "live_timer",
    "today_sec",
    "week_sec",
    "total_sec",
    "streak",
    "ranking",
    "target_school",
    "exam_year",
    "goal",
]
STAT_FIELDS = {"today_sec", "week_sec", "total_sec", "streak"}
PROJECTION = {
    "task": {
        "task_title": {"title"},
        "task_progress": {"estimatedMin", "dueDate", "done", "doneAt"},
    },
    "subject": {"subject": {"name"}},
    "session": {
        "session_time": {"date", "actualSec", "status", "conflict_flag", "validation_issue"}
    },
}


class MistakeChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=500)
    revision: int = Field(strict=True, ge=1, le=2147483647)
    images: StrictBool = False


class GrantInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: str = Field(pattern=r"^(legacy|[0-9a-f]{32})$")
    confirmed: StrictBool
    fields: list[FieldName] = Field(max_length=14)
    history_from: AwareDatetime | None = None
    history_to: AwareDatetime | None = None
    expires_at: AwareDatetime | None = None
    mistakes: list[MistakeChoice] = Field(default_factory=list, max_length=50)


def instant(value):
    if value is None:
        return None
    return (
        int(value.replace(tzinfo=UTC).timestamp() * 1000000)
        if not value.tzinfo
        else int(value.timestamp() * 1000000)
    )


def read_grant(member):
    data = member.share_grant or {}
    return {
        "revision": member.share_revision or "legacy",
        "fields": data.get("fields", []),
        "mistakes": data.get("mistakes", []),
        **{
            key: datetime.fromtimestamp(data[key] / 1000000, UTC).isoformat()
            if data.get(key) is not None
            else None
            for key in ("history_from", "history_to", "expires_at", "granted_at")
        },
    }


def save_grant(db, request, member, body):
    if not member.sharing_confirmed:
        raise ApiError(403, 40301, "请先确认房间基本状态共享")
    if (member.share_revision or "legacy") != body.revision:
        raise ApiError(409, 40901, "共享设置已变更，请刷新后重新确认")
    now = instant(utcnow())
    start, end, expiry = map(instant, (body.history_from, body.history_to, body.expires_at))
    if not body.confirmed or len(set(body.fields)) != len(body.fields):
        raise ApiError(400, 40001, "请逐项选择并确认共享范围")
    if (start is not None or end is not None) and not (
        start is not None and end is not None and 0 <= start < end <= now
    ):
        raise ApiError(400, 40001, "请指定有效的历史起止时间")
    if expiry is not None and expiry <= now:
        raise ApiError(400, 40001, "有效期必须在将来")
    if "ranking" in body.fields and not set(body.fields) & (STAT_FIELDS - {"streak"}):
        raise ApiError(400, 40001, "参加排行需另选对应时长")
    choices = {c.id: c for c in body.mistakes}
    if choices:
        rows = db.scalars(
            select(LearningRecord).where(
                LearningRecord.user_id == member.user_id,
                LearningRecord.id.in_(choices),
                LearningRecord.deleted == 0,
            )
        ).all()
        if (
            len(choices) != len(body.mistakes)
            or len(rows) != len(choices)
            or any(
                row.revision != choices[row.id].revision
                or json.loads(row.body).get("type") != "mistake"
                for row in rows
            )
        ):
            raise ApiError(409, 40901, "所选错题已变更，请重新选择")
    grant = dict(
        fields=sorted(body.fields),
        granted_at=now,
        history_from=start,
        history_to=end,
        expires_at=expiry,
        mistakes=[c.model_dump() for c in body.mistakes],
    )
    granted = bool(body.fields or choices)
    revision = uuid4().hex
    result = db.execute(
        update(RoomMember)
        .where(
            RoomMember.id == member.id,
            RoomMember.room_id == member.room_id,
            RoomMember.user_id == member.user_id,
            RoomMember.share_revision == member.share_revision,
            RoomMember.sharing_confirmed.is_(True),
            RoomMember.room_id.in_(select(Room.id).where(Room.dissolved_at.is_(None))),
        )
        .values(share_grant=grant if granted else None, share_revision=revision)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise ApiError(409, 40901, "成员或授权已变更，请重新确认")
    detail = {
        **grant,
        "room_id": member.room_id,
        "purpose": "room_study",
        "revision": revision,
        "previous": body.revision,
    }
    detail["mistakes"] = [
        {**c, "id": sha256(c["id"].encode()).hexdigest()} for c in grant["mistakes"]
    ]
    audit(
        db,
        request,
        "room.share.grant" if granted else "room.share.revoke",
        user_id=member.user_id,
        detail=json.dumps(detail),
    )
    db.refresh(member)
    state = read_grant(member)
    db.commit()
    return state


def active(member, viewer, now):
    data = member.share_grant
    if (
        not data
        or not member.sharing_confirmed
        or not viewer.sharing_confirmed
        or (data["expires_at"] is not None and data["expires_at"] <= now)
    ):
        return None
    return {
        **data,
        "since": max(data["granted_at"], instant(member.joined_at), instant(viewer.joined_at)),
        "scope": (member.room_id, member.share_revision, instant(viewer.joined_at)),
    }


def audience(db, viewer_id, owner_id, room_id=None):
    peer = aliased(RoomMember)
    q = (
        select(RoomMember, peer)
        .join(peer, peer.room_id == RoomMember.room_id)
        .join(Room, Room.id == RoomMember.room_id)
        .join(User, User.id == RoomMember.user_id)
        .where(
            RoomMember.user_id == owner_id,
            peer.user_id == viewer_id,
            Room.dissolved_at.is_(None),
            User.status == "active",
            User.is_private_mode.is_(False),
        )
        .order_by(RoomMember.room_id)
        .execution_options(populate_existing=True)
    )
    if room_id is not None:
        q = q.where(RoomMember.room_id == room_id)
    now = instant(utcnow())
    return [g for owner, viewer in db.execute(q) if (g := active(owner, viewer, now))]


def version(grants):
    return sha256(json.dumps([g["scope"] for g in grants]).encode()).hexdigest()


def in_range(grant, stamp):
    return stamp is not None and (
        stamp >= grant["since"]
        or (
            grant["history_from"] is not None
            and grant["history_from"] <= stamp < grant["history_to"]
        )
    )


def projection(row, record, grants):
    kind = record["type"]
    keys = set()
    for g in grants:
        if kind == "mistake":
            for choice in g["mistakes"]:
                if row.id == choice["id"] and row.revision == choice["revision"]:
                    keys.update(("content", "idea", "analysis", "reason", "tags", "chapter"))
                    if choice["images"]:
                        keys.update(("images", "answerImages"))
            continue
        stamp = instant(row.share_origin_at)
        # Older offline records must not become new just because they synced today.
        local = record.get("startedAt" if kind == "session" else "createdAt")
        if local is not None and (type(local) is not int or not in_range(g, local * 1000)):
            continue
        if not in_range(g, stamp):
            continue
        fields = set(g["fields"])
        allowed = set().union(*(v for k, v in PROJECTION.get(kind, {}).items() if k in fields))
        if allowed and "subject" in fields:
            allowed.add("subjectId")
        keys.update(allowed)
    if keys:
        return {"type": kind, "id": row.id, **{k: v for k, v in record.items() if k in keys}}
    return None


def image_allowed(db, viewer, owner_id, key):
    grants = audience(db, viewer.id, owner_id)
    ids = {c["id"] for g in grants for c in g["mistakes"] if c["images"]}
    if not ids:
        return False
    for row in db.scalars(
        select(LearningRecord).where(
            LearningRecord.user_id == owner_id,
            LearningRecord.id.in_(ids),
            LearningRecord.deleted == 0,
        )
    ):
        record = json.loads(row.body)
        if record.get("type") == "mistake":
            visible = projection(row, record, grants) or {}
            if key in (visible.get("images") or []) + (visible.get("answerImages") or []):
                return True
    return False
