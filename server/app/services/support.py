"""客服工单业务：用户提交、客服回复、内部备注与状态机。"""

import secrets

from sqlalchemy import select, update

from ..errors import ApiError
from ..models import Attachment, SupportMessage, SupportTicket, User
from ..time import utcnow

OPEN_STATUSES = {"open", "processing", "waiting_user"}
STATUSES = OPEN_STATUSES | {"resolved", "closed"}


def _ticket_no():
    return "TK" + utcnow().strftime("%Y%m%d") + secrets.token_hex(4).upper()


def _minutes(start, end):
    if start is None or end is None:
        return None
    return max(0, int((end - start).total_seconds() // 60))


def _resolve_attachment_ids(db, user, ids=None, keys=None):
    ids = list(dict.fromkeys(ids or []))
    keys = [key for key in dict.fromkeys(keys or []) if key]
    if ids:
        owned = db.scalars(
            select(Attachment.id).where(
                Attachment.id.in_(ids),
                Attachment.uploader_id == user.id,
                Attachment.deleted_at.is_(None),
            )
        ).all()
        if set(owned) != set(ids):
            raise ApiError(403, 40301, "附件不属于当前用户")
    if keys:
        rows = db.scalars(
            select(Attachment).where(
                Attachment.object_key.in_(keys),
                Attachment.uploader_id == user.id,
                Attachment.deleted_at.is_(None),
            )
        ).all()
        if {row.object_key for row in rows} != set(keys):
            raise ApiError(403, 40301, "附件不属于当前用户")
        ids = list(dict.fromkeys([*ids, *[row.id for row in rows]]))
    if len(ids) > 9:
        raise ApiError(400, 40001, "附件最多九个")
    return ids


def _attachment_payload(db, ids):
    if not ids:
        return []
    rows = db.scalars(select(Attachment).where(Attachment.id.in_(ids))).all()
    return [
        {
            "id": item.id,
            "key": item.object_key,
            "url": f"/api/v1/attachments/view?key={item.object_key}",
            "content_type": item.content_type,
            "width": item.width,
            "height": item.height,
            "size": item.size_bytes,
        }
        for item in rows
        if not item.deleted_at
    ]


def create_ticket(
    db, user, category, subject, description, attachment_ids=None, attachment_keys=None
):
    ids = _resolve_attachment_ids(db, user, attachment_ids, attachment_keys)
    row = SupportTicket(
        ticket_no=_ticket_no(),
        user_id=user.id,
        category=category,
        subject=subject,
        description=description,
        attachment_ids=ids,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def ticket_payload(db, row, *, include_internal=False):
    messages = db.scalars(
        select(SupportMessage).where(SupportMessage.ticket_id == row.id).order_by(SupportMessage.id)
    ).all()
    visible = [
        {
            "id": m.id,
            "author_id": m.author_id,
            "body": m.body,
            "internal": bool(m.internal),
            "attachments": _attachment_payload(db, m.attachment_ids),
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in messages
        if include_internal or not m.internal
    ]
    assignee = None
    if row.assignee_id:
        user = db.get(User, row.assignee_id)
        assignee = user.nickname if user else None
    attachments = _attachment_payload(db, row.attachment_ids)
    return {
        "ticket_no": row.ticket_no,
        "category": row.category,
        "subject": row.subject,
        "description": row.description,
        "priority": row.priority,
        "status": row.status,
        "attachment_ids": row.attachment_ids or [],
        "attachments": attachments,
        "rating": row.rating,
        "rating_comment": row.rating_comment or "",
        "rated_at": row.rated_at.isoformat() if row.rated_at else None,
        "assignee_id": row.assignee_id,
        "assignee": assignee,
        "first_response_at": row.first_response_at.isoformat()
        if row.first_response_at
        else None,
        "first_response_minutes": _minutes(row.created_at, row.first_response_at),
        "resolution_minutes": _minutes(row.created_at, row.closed_at),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "closed_at": row.closed_at.isoformat() if row.closed_at else None,
        "messages": visible,
    }


def get_ticket(db, ticket_no, user=None):
    row = db.scalar(select(SupportTicket).where(SupportTicket.ticket_no == ticket_no))
    if row is None:
        raise ApiError(404, 40401, "工单不存在")
    if user is not None and row.user_id != user.id:
        raise ApiError(404, 40401, "工单不存在")
    return row


def add_message(
    db,
    row,
    author,
    body,
    internal=False,
    attachment_ids=None,
    attachment_keys=None,
):
    if row.status in {"resolved", "closed"}:
        raise ApiError(409, 40901, "工单已结束，请重新提交工单")
    if internal and author.role != "admin":
        raise ApiError(403, 40301, "无权添加内部备注")
    ids = _resolve_attachment_ids(db, author, attachment_ids, attachment_keys)
    if author.role == "admin" and row.assignee_id is None:
        row.assignee_id = author.id
    if author.role == "admin" and not internal and row.first_response_at is None:
        row.first_response_at = utcnow()
    msg = SupportMessage(
        ticket_id=row.id,
        author_id=author.id,
        body=body,
        attachment_ids=ids,
        internal=1 if internal else 0,
    )
    if internal:
        row.status = "processing"
    elif author.role == "admin":
        row.status = "waiting_user" if row.status != "closed" else row.status
    else:
        row.status = "processing" if row.status != "closed" else row.status
    row.updated_at = utcnow()
    db.add(msg)
    db.commit()
    return msg


def rate_ticket(db, row, user, rating, comment=""):
    if row.user_id != user.id:
        raise ApiError(404, 40401, "工单不存在")
    if row.status not in {"resolved", "closed"}:
        raise ApiError(409, 40901, "工单结束后才能评价")
    if row.rating is not None:
        raise ApiError(409, 40902, "该工单已评价")
    result = db.execute(
        update(SupportTicket)
        .where(
            SupportTicket.id == row.id,
            SupportTicket.rating.is_(None),
            SupportTicket.status.in_(["resolved", "closed"]),
        )
        .values(
            rating=rating,
            rating_comment=comment.strip(),
            rated_at=utcnow(),
            updated_at=utcnow(),
        )
    )
    if result.rowcount != 1:
        db.rollback()
        raise ApiError(409, 40902, "该工单已评价或状态已变化")
    db.commit()
    db.refresh(row)
    return row


def update_ticket(db, row, admin, *, status=None, priority=None, assignee_id=None):
    if status is not None:
        if status not in STATUSES:
            raise ApiError(400, 40001, "未知工单状态")
        row.status = status
        row.closed_at = utcnow() if status in {"resolved", "closed"} else None
        if status not in {"resolved", "closed"} and row.rating is not None:
            row.rating = None
            row.rating_comment = ""
            row.rated_at = None
    if priority is not None:
        row.priority = priority
    if assignee_id is not None:
        if assignee_id == 0:
            row.assignee_id = None
        else:
            agent = db.get(User, assignee_id)
            if agent is None or agent.role != "admin" or agent.status != "active":
                raise ApiError(404, 40401, "客服账号不存在")
            row.assignee_id = assignee_id
    row.updated_at = utcnow()
    db.commit()
    return row


def list_user_tickets(db, user_id, limit=50):
    rows = db.scalars(
        select(SupportTicket)
        .where(SupportTicket.user_id == user_id)
        .order_by(SupportTicket.id.desc())
        .limit(limit)
    ).all()
    return [ticket_payload(db, row) for row in rows]


def list_admin_tickets(db, status=None, assignee=None, current_admin_id=None, limit=100):
    query = select(SupportTicket).order_by(SupportTicket.id.desc()).limit(limit)
    if status:
        if status not in STATUSES:
            raise ApiError(400, 40001, "未知工单状态")
        query = query.where(SupportTicket.status == status)
    if assignee == "me":
        query = query.where(SupportTicket.assignee_id == current_admin_id)
    elif assignee == "unassigned":
        query = query.where(SupportTicket.assignee_id.is_(None))
    elif assignee:
        raise ApiError(400, 40001, "未知分配筛选")
    rows = db.scalars(query).all()
    return [ticket_payload(db, row, include_internal=True) for row in rows]


def list_agents(db):
    rows = db.scalars(
        select(User).where(User.role == "admin", User.status == "active").order_by(User.id)
    ).all()
    return [{"id": row.id, "nickname": row.nickname, "email": row.email} for row in rows]
