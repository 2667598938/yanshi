"""客服工单业务：用户提交、客服回复、内部备注与状态机。"""

import secrets
from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy import func, or_, select, update

from ..errors import ApiError
from ..models import Attachment, SupportMessage, SupportShift, SupportTicket, User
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


def _least_loaded_agent(db):
    agents = db.scalars(
        select(User).where(User.role == "admin", User.status == "active").order_by(User.id)
    ).all()
    if not agents:
        return None
    loads = dict(
        db.execute(
            select(SupportTicket.assignee_id, func.count(SupportTicket.id))
            .where(
                SupportTicket.assignee_id.is_not(None),
                SupportTicket.status.in_(OPEN_STATUSES),
            )
            .group_by(SupportTicket.assignee_id)
        ).all()
    )
    return min(agents, key=lambda agent: (int(loads.get(agent.id, 0)), agent.id))


def auto_assign_ticket(db, row):
    """按当前未结束工单数轮询，选择负载最低的启用管理员。"""
    if row.assignee_id is not None:
        return row.assignee_id
    agent = _least_loaded_agent(db)
    if agent is not None:
        row.assignee_id = agent.id
        row.assignment_source = "auto"
        row.updated_at = utcnow()
    return row.assignee_id


def create_ticket(
    db,
    user,
    category,
    subject,
    description,
    attachment_ids=None,
    attachment_keys=None,
    auto_dispatch=False,
    client_intent=None,
):
    ids = _resolve_attachment_ids(db, user, attachment_ids, attachment_keys)
    row = SupportTicket(
        ticket_no=_ticket_no(),
        client_intent=client_intent,
        user_id=user.id,
        category=category,
        subject=subject,
        description=description,
        attachment_ids=ids,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        if not client_intent:
            raise
        existing = db.scalar(select(SupportTicket).where(
            SupportTicket.user_id == user.id, SupportTicket.client_intent == client_intent
        ))
        if existing is None:
            raise
        if (existing.category, existing.subject, existing.description, sorted(existing.attachment_ids or [])) != (
            category, subject, description, sorted(ids)
        ):
            raise ApiError(409, 40901, "本次提交内容已改变，请以新工单提交")
        existing._intent_replayed = True
        return existing
    if auto_dispatch:
        auto_assign_ticket(db, row)
    db.commit()
    db.refresh(row)
    return row


def _sla_limits(db):
    settings = db.info.get("settings")
    first = max(1, min(10080, int(getattr(settings, "support_first_response_minutes", 30) or 30)))
    resolution = max(
        1, min(43200, int(getattr(settings, "support_resolution_minutes", 1440) or 1440))
    )
    return first, resolution


def _sla_payload(row, limits, at=None):
    """SLA 只算首响和解决两个时限；未关闭工单按当前时间判断是否已超时。"""
    at = at or utcnow()
    first_limit, resolution_limit = limits
    first_due = row.created_at + timedelta(minutes=first_limit)
    resolution_due = row.created_at + timedelta(minutes=resolution_limit)
    first_breached = (
        row.first_response_at > first_due
        if row.first_response_at is not None
        else at > first_due and row.status in OPEN_STATUSES
    )
    resolution_breached = (
        row.closed_at > resolution_due
        if row.closed_at is not None
        else at > resolution_due and row.status in OPEN_STATUSES
    )
    return {
        "first_response_limit_minutes": first_limit,
        "resolution_limit_minutes": resolution_limit,
        "first_response_due_at": first_due.isoformat(),
        "resolution_due_at": resolution_due.isoformat(),
        "first_response_breached": bool(first_breached),
        "resolution_breached": bool(resolution_breached),
    }


def shift_payload(row, at=None):
    at = at or utcnow()
    minutes = _minutes(row.started_at, row.ended_at or at) or 0
    return {
        "id": row.id,
        "admin_id": row.admin_id,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "ended_at": row.ended_at.isoformat() if row.ended_at else None,
        "minutes": minutes,
        "open": row.ended_at is None,
        "note": row.note or "",
    }


def clock_in(db, admin, note=""):
    opened = db.scalar(
        select(SupportShift)
        .where(SupportShift.admin_id == admin.id, SupportShift.ended_at.is_(None))
        .order_by(SupportShift.id.desc())
    )
    if opened:
        raise ApiError(409, 40901, "已处于上班状态，请先下班")
    row = SupportShift(admin_id=admin.id, started_at=utcnow(), note=(note or "").strip()[:200])
    db.add(row)
    db.commit()
    db.refresh(row)
    return shift_payload(row)


def clock_out(db, admin):
    row = db.scalar(
        select(SupportShift)
        .where(SupportShift.admin_id == admin.id, SupportShift.ended_at.is_(None))
        .order_by(SupportShift.id.desc())
    )
    if not row:
        raise ApiError(409, 40901, "当前没有未结束的上班记录")
    row.ended_at = utcnow()
    if row.ended_at <= row.started_at:
        row.ended_at = row.started_at + timedelta(seconds=60)
    db.commit()
    db.refresh(row)
    return shift_payload(row)


def current_shift(db, admin):
    row = db.scalar(
        select(SupportShift)
        .where(SupportShift.admin_id == admin.id, SupportShift.ended_at.is_(None))
        .order_by(SupportShift.id.desc())
    )
    return shift_payload(row) if row else None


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
        "assignment_source": row.assignment_source or "manual",
        "follow_up_status": row.follow_up_status or "none",
        "follow_up_note": row.follow_up_note or "",
        "followed_up_by": row.followed_up_by,
        "followed_up_at": row.followed_up_at.isoformat() if row.followed_up_at else None,
        "first_response_at": row.first_response_at.isoformat() if row.first_response_at else None,
        "first_response_minutes": _minutes(row.created_at, row.first_response_at),
        "resolution_minutes": _minutes(row.created_at, row.closed_at),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "closed_at": row.closed_at.isoformat() if row.closed_at else None,
        "sla": _sla_payload(row, _sla_limits(db)),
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
        row.assignment_source = "reply"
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
    values = {
        "rating": rating,
        "rating_comment": comment.strip(),
        "rated_at": utcnow(),
        "updated_at": utcnow(),
    }
    if rating <= 3:
        values["priority"] = "high"
        values["follow_up_status"] = "pending"
    result = db.execute(
        update(SupportTicket)
        .where(
            SupportTicket.id == row.id,
            SupportTicket.rating.is_(None),
            SupportTicket.status.in_(["resolved", "closed"]),
        )
        .values(**values)
    )
    if result.rowcount != 1:
        db.rollback()
        raise ApiError(409, 40902, "该工单已评价或状态已变化")
    db.commit()
    db.refresh(row)
    return row


def follow_up_ticket(db, row, admin, status, note=""):
    if status not in {"pending", "done"}:
        raise ApiError(400, 40001, "回访状态只能是 pending 或 done")
    if row.rating is None or row.rating > 3:
        raise ApiError(409, 40901, "只有低分评价工单需要回访")
    row.follow_up_status = status
    row.follow_up_note = note.strip()
    row.followed_up_by = admin.id
    row.followed_up_at = utcnow() if status == "done" else None
    row.updated_at = utcnow()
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
            row.follow_up_status = "none"
            row.follow_up_note = ""
            row.followed_up_by = None
            row.followed_up_at = None
    if priority is not None:
        row.priority = priority
    if assignee_id is not None:
        if assignee_id == 0:
            row.assignee_id = None
            row.assignment_source = "manual"
        else:
            agent = db.get(User, assignee_id)
            if agent is None or agent.role != "admin" or agent.status != "active":
                raise ApiError(404, 40401, "客服账号不存在")
            row.assignee_id = assignee_id
            row.assignment_source = "manual"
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
    if status == "unfinished":
        query = query.where(SupportTicket.status.in_(OPEN_STATUSES))
    elif status:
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


def report(db, days=30):
    """客服绩效、打卡工时与 SLA：工时只来自打卡，SLA 按配置阈值计算。"""
    days = max(1, min(90, int(days)))
    now = utcnow()
    since = now - timedelta(days=days)
    limits = _sla_limits(db)
    agents = list_agents(db)
    tickets = db.scalars(
        select(SupportTicket).where(SupportTicket.created_at >= since).limit(10000)
    ).all()
    messages = db.scalars(
        select(SupportMessage)
        .where(SupportMessage.created_at >= since, SupportMessage.internal == 0)
        .limit(50000)
    ).all()
    shifts = db.scalars(
        select(SupportShift)
        .where(
            SupportShift.started_at < now,
            or_(SupportShift.ended_at.is_(None), SupportShift.ended_at >= since),
        )
        .limit(10000)
    ).all()
    message_stats = {}
    for message in messages:
        stats = message_stats.setdefault(message.author_id, {"messages": 0, "days": set()})
        stats["messages"] += 1
        stats["days"].add(message.created_at.date().isoformat())
    shift_stats = {}
    for shift in shifts:
        start = max(shift.started_at, since)
        end = min(shift.ended_at or now, now)
        stat = shift_stats.setdefault(shift.admin_id, {"minutes": 0, "open": False})
        if end > start:
            stat["minutes"] += int((end - start).total_seconds() // 60)
        if shift.ended_at is None:
            stat["open"] = True
    rows = []
    for agent in agents:
        mine = [row for row in tickets if row.assignee_id == agent["id"]]
        rated = [row for row in mine if row.rating is not None]
        first = [
            max(0, int((row.first_response_at - row.created_at).total_seconds() // 60))
            for row in mine
            if row.first_response_at is not None
        ]
        resolved = [
            max(0, int((row.closed_at - row.created_at).total_seconds() // 60))
            for row in mine
            if row.closed_at is not None
        ]
        slas = [_sla_payload(row, limits, now) for row in mine]
        first_breaches = sum(1 for item in slas if item["first_response_breached"])
        resolution_breaches = sum(1 for item in slas if item["resolution_breached"])
        breached = sum(
            1 for item in slas if item["first_response_breached"] or item["resolution_breached"]
        )
        stats = message_stats.get(agent["id"], {"messages": 0, "days": set()})
        shift_stat = shift_stats.get(agent["id"], {"minutes": 0, "open": False})
        rows.append(
            {
                "agent_id": agent["id"],
                "agent_nickname": agent["nickname"],
                "assigned": len(mine),
                "open": sum(1 for row in mine if row.status in OPEN_STATUSES),
                "resolved": sum(1 for row in mine if row.status in {"resolved", "closed"}),
                "first_response_avg_minutes": round(sum(first) / len(first), 1) if first else None,
                "resolution_avg_minutes": round(sum(resolved) / len(resolved), 1)
                if resolved
                else None,
                "rating_avg": round(sum(row.rating for row in rated) / len(rated), 2)
                if rated
                else None,
                "rating_count": len(rated),
                "low_ratings": sum(1 for row in rated if row.rating <= 3),
                "public_messages": stats["messages"],
                "active_days": len(stats["days"]),
                "work_minutes": shift_stat["minutes"],
                "clocked_in": shift_stat["open"],
                "first_response_breaches": first_breaches,
                "resolution_breaches": resolution_breaches,
                "sla_breached": breached,
                "sla_compliance_rate": round((len(mine) - breached) * 100 / len(mine), 1)
                if mine
                else None,
            }
        )
    all_slas = [_sla_payload(row, limits, now) for row in tickets]
    first_breaches = sum(1 for item in all_slas if item["first_response_breached"])
    resolution_breaches = sum(1 for item in all_slas if item["resolution_breached"])
    breached_tickets = sum(
        1 for item in all_slas if item["first_response_breached"] or item["resolution_breached"]
    )
    return {
        "from": since.isoformat(),
        "days": days,
        "note": "工时只统计后台上下班打卡；SLA 按首响与解决阈值计算，未关闭工单按当前时间判断是否超时",
        "sla": {
            "first_response_limit_minutes": limits[0],
            "resolution_limit_minutes": limits[1],
            "tickets": len(tickets),
            "first_response_breaches": first_breaches,
            "resolution_breaches": resolution_breaches,
            "breached_tickets": breached_tickets,
        },
        "agents": rows,
    }


def list_agents(db):
    rows = db.scalars(
        select(User).where(User.role == "admin", User.status == "active").order_by(User.id)
    ).all()
    return [{"id": row.id, "nickname": row.nickname, "email": row.email} for row in rows]
