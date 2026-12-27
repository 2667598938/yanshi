"""受邀或审批入房并确认共享的成员构成好友小组；不同房间相互隔离。"""

import json

from sqlalchemy import func, select

from app.errors import ApiError
from app.models import LearningChange, LearningRecord, User
from app.modules.account.services.session_records import display_records
from app.modules.rooms.services import sharing
from app.modules.study.services.records import record_type


def shared_user_ids(viewer_id, room_id=None):
    """A direct, confirmed membership in a live room is the sole sharing boundary.

    Legacy StudyGroupMember rows never grant access. Room membership is not
    transitive: a friend's other roommates do not become the viewer's friends.
    """
    from app.models import Room, RoomMember

    rooms = (
        select(RoomMember.room_id)
        .join(Room, Room.id == RoomMember.room_id)
        .where(
            RoomMember.user_id == viewer_id,
            RoomMember.sharing_confirmed.is_(True),
            Room.dissolved_at.is_(None),
        )
    )
    if room_id is not None:
        rooms = rooms.where(Room.id == room_id)
    return (
        select(RoomMember.user_id)
        .where(
            RoomMember.room_id.in_(rooms),
            RoomMember.sharing_confirmed.is_(True),
        )
        .distinct()
    )


def same_group(db, viewer_id, owner_id):
    return (
        db.scalar(
            select(User.id)
            .where(
                User.id == owner_id,
                User.id.in_(shared_user_ids(viewer_id)),
            )
            .limit(1)
        )
        is not None
    )


def can_read(db, viewer, owner):
    return bool(
        owner
        and owner.status == "active"
        and (
            viewer.id == owner.id
            or (not owner.is_private_mode and same_group(db, viewer.id, owner.id))
        )
    )


def require_read(db, viewer, owner_id):
    owner = db.get(User, owner_id)
    if not can_read(db, viewer, owner):
        raise ApiError(404, 40401, "学习数据不可见")
    return owner


FIELDS = {
    "subject": {"id", "name", "color", "icon", "tags", "order", "archived"},
    "session": {
        "id",
        "subjectId",
        "mode",
        "activityType",
        "content",
        "learningContent",
        "actualSec",
        "status",
        "date",
        "startedAt",
        "endedAt",
        "plannedMin",
        "conflict_flag",
        "validation_issue",
    },
    "task": {
        "id",
        "title",
        "subjectId",
        "phase",
        "acceptCriteria",
        "dueDate",
        "estimatedMin",
        "done",
        "doneAt",
        "createdAt",
    },
    "mistake": {
        "id",
        "subjectId",
        "content",
        "idea",
        "analysis",
        "reason",
        "tags",
        "images",
        "answerImages",
        "stage",
        "mastered",
        "nextReviewAt",
        "chapter",
        "sessionId",
        "sourceDate",
        "history",
        "createdAt",
        "updatedAt",
    },
}


def project(record):
    kind = record.get("type")
    return {
        "type": kind,
        **{k: v for k, v in record.items() if k in FIELDS.get(kind, set())},
    }


def _scope(db, viewer, owner_id, room_id):
    require_read(db, viewer, owner_id)
    return None if viewer.id == owner_id else sharing.audience(db, viewer.id, owner_id, room_id)


def _project_page(db, owner_id, rows, grants):
    current = [row for row in rows if not row.deleted]
    displayed = display_records(db, owner_id, [json.loads(row.body) for row in current])
    return {
        row.id: item
        for row, r in zip(current, displayed, strict=True)
        if r
        and r.get("type") in FIELDS
        and (item := (project(r) if grants is None else sharing.projection(row, r, grants)))
    }


def _scope_changed(db, viewer, owner_id, room_id, grants):
    # 翻页期间可能更换授权、过期或退房。只比对最初读取的范围，不合并后来新增的许可。
    if grants is None:
        return False
    current = sharing.audience(db, viewer.id, owner_id, room_id)
    return sharing.version(grants) != sharing.version(current)


def shared_records(db, viewer, owner_id, after="", kind=None, room_id=None):
    grants = _scope(db, viewer, owner_id, room_id)
    if grants == []:
        return {"items": [], "next": None, "cursor": 0, "scope": sharing.version([])}
    cursor = (
        db.scalar(select(func.max(LearningChange.id)).where(LearningChange.user_id == owner_id))
        or 0
    )
    kinds = set(FIELDS)
    if grants is not None:
        fields = {f for g in grants for f in g["fields"]}
        kinds = {k for k, v in sharing.PROJECTION.items() if fields.intersection(v)}
        if any(g["mistakes"] for g in grants):
            kinds.add("mistake")
    if kind:
        kinds.intersection_update({kind})
    query = (
        select(LearningRecord)
        .where(
            LearningRecord.user_id == owner_id,
            LearningRecord.deleted == 0,
            record_type(db).in_(kinds),
        )
        .order_by(LearningRecord.id)
    )
    items = []
    while kinds and len(items) < 200:
        rows = db.scalars(query.where(LearningRecord.id > after).limit(200)).all()
        items.extend(_project_page(db, owner_id, rows, grants).values())
        if len(rows) < 200:
            break
        after = rows[-1].id
    if _scope_changed(db, viewer, owner_id, room_id, grants):
        return {"items": [], "next": None, "cursor": 0, "scope": sharing.version([])}
    # Never expose an unshared row's identifier as a continuation token.
    return {
        "items": items[:200],
        "next": items[199]["id"] if len(items) >= 200 else None,
        "cursor": cursor,
        "scope": sharing.version(grants or []),
    }


def shared_changes(db, viewer, owner_id, since, room_id=None):
    """Recheck ACL on every page. Never reveal a hidden ID in a tombstone."""
    grants = _scope(db, viewer, owner_id, room_id)
    if grants == []:
        return {
            "items": [],
            "cursor": 0,
            "has_more": False,
            "scope": sharing.version([]),
            "reset": False,
        }
    changes = db.scalars(
        select(LearningChange)
        .where(LearningChange.user_id == owner_id, LearningChange.id > since)
        .order_by(LearningChange.id)
        .limit(200)
    ).all()
    public_ids = {c.record_id for c in changes if c.record_type in FIELDS}
    rows = (
        {
            row.id: row
            for row in db.scalars(
                select(LearningRecord).where(
                    LearningRecord.user_id == owner_id, LearningRecord.id.in_(public_ids)
                )
            ).all()
        }
        if public_ids
        else {}
    )
    displayed = _project_page(db, owner_id, rows.values(), grants)
    items = {}
    reset = False
    for c in changes:
        if c.record_type not in FIELDS:
            reset = reset or bool(grants and c.revision > 1)
            continue
        row = rows.get(c.record_id)
        item = displayed.get(c.record_id)
        if (
            grants is not None
            and item is None
            and not (
                row and row.deleted and sharing.projection(row, {"type": c.record_type}, grants)
            )
        ):
            # A previously shared mistake revision, retyped row or moved time
            # may no longer be visible. Purge via a fresh snapshot without its ID.
            reset = reset or bool(grants and (c.revision > 1 or not row))
            continue
        items[c.record_id] = {"id": c.record_id, "record": item}
    if _scope_changed(db, viewer, owner_id, room_id, grants):
        return {
            "items": [],
            "cursor": 0,
            "has_more": False,
            "scope": sharing.version([]),
            "reset": True,
        }
    return {
        "items": list(items.values()),
        "cursor": changes[-1].id if changes else since,
        "has_more": len(changes) == 200,
        "scope": sharing.version(grants or []),
        "reset": reset,
    }
