"""计划班次、当班派单、站内提醒与超时升级。"""

from datetime import UTC, datetime, time, timedelta

from sqlalchemy import select, update

from ..database import begin_development_transaction
from ..errors import ApiError
from ..models import User
from ..models.support import SupportAlert as Alert
from ..models.support import SupportSchedule as Schedule
from ..models.support import SupportTicket as Ticket
from ..serializers import iso
from ..time import utcnow
from . import operation_policy
from .messages import create_message


def payload(row, now):
    return dict(
        id=row.id,
        admin_id=row.admin_id,
        starts_at=iso(row.starts_at),
        ends_at=iso(row.ends_at),
        on_duty=row.starts_at <= now < row.ends_at,
    )


def shifts(db, start):
    if not 2 <= start.year <= 9998:
        raise ApiError(400, 40001, "排班日期越界")
    left = datetime.combine(start, time.min)
    now = utcnow()
    rows = db.scalars(
        select(Schedule)
        .where(
            Schedule.cancelled_at.is_(None),
            Schedule.ends_at > left,
            Schedule.starts_at < left + timedelta(days=7),
        )
        .order_by(Schedule.starts_at, Schedule.id)
    )
    return [payload(r, now) for r in rows]


def schedule(db, admin, body):
    start, end = [dt.astimezone(UTC).replace(tzinfo=None) for dt in (body.starts_at, body.ends_at)]
    now = utcnow()
    if start >= end or end <= now or end - start > timedelta(days=1):
        raise ApiError(400, 40001, "班次须在未来结束，且时长不超过 24 小时")
    begin_development_transaction(db)
    agent = db.scalar(
        select(User)
        .where(User.id == body.admin_id, User.role == "admin", User.status == "active")
        .with_for_update()
    )
    if agent is None:
        raise ApiError(404, 40401, "客服不可用")
    if db.scalar(
        select(Schedule.id)
        .where(
            Schedule.admin_id == agent.id,
            Schedule.cancelled_at.is_(None),
            Schedule.starts_at < end,
            Schedule.ends_at > start,
        )
        .limit(1)
    ):
        raise ApiError(409, 40901, "同一客服的班次不能重叠")
    row = Schedule(admin_id=agent.id, starts_at=start, ends_at=end, created_by=admin.id)
    db.add(row)
    db.flush()
    return payload(row, now)


def cancel(db, shift_id):
    now = utcnow()
    count = db.execute(
        update(Schedule)
        .where(Schedule.id == shift_id, Schedule.cancelled_at.is_(None), Schedule.ends_at > now)
        .values(cancelled_at=now)
    ).rowcount
    if not count:
        raise ApiError(409, 40901, "班次已结束、取消或不存在")


def on_duty(db, agents, now):
    ids = set(
        db.scalars(
            select(Schedule.admin_id).where(
                Schedule.cancelled_at.is_(None), Schedule.starts_at <= now, Schedule.ends_at > now
            )
        )
    )
    # 空档期沿用原来的启用管理员池，避免工单无人处理。
    return [a for a in agents if a.id in ids] or agents


def _send(db, agents, duty, now, kind, minutes, overdue):
    from .support import OPEN_STATUSES

    phase = kind + ("_overdue" if overdue else "_soon")
    threshold = now - timedelta(minutes=minutes)
    lead = timedelta(seconds=min(600, minutes * 60 // 5))
    sent = (
        select(Alert.ticket_id).where(Alert.ticket_id == Ticket.id, Alert.phase == phase).exists()
    )
    unfinished = (
        Ticket.first_response_at.is_(None) if kind == "first" else Ticket.closed_at.is_(None)
    )
    due = (
        Ticket.created_at < threshold
        if overdue
        else Ticket.created_at.between(threshold, threshold + lead)
    )
    deadline = getattr(Ticket, kind + "_due")
    reminder = getattr(Ticket, kind + "_reminder")
    snapshot_due = (deadline < now) if overdue else ((deadline >= now) & (reminder <= now))
    due = snapshot_due | (deadline.is_(None) & due)
    rows = db.scalars(
        select(Ticket)
        .where(Ticket.status.in_(OPEN_STATUSES), unfinished, due, ~sent)
        .order_by(Ticket.created_at, Ticket.id)
        .limit(100)
        .with_for_update(skip_locked=True)
    ).all()
    label = "首响" if kind == "first" else "解决"
    title = f"工单{label}" + ("已超时" if overdue else "即将到期")
    for row in rows:
        stored = getattr(row, kind + "_due")
        duration = int((stored - row.created_at).total_seconds() // 60) if stored else minutes
        assigned = agents.get(row.assignee_id)
        recipients = {a.id: a for a in duty} if overdue or not assigned else {}
        if assigned:
            recipients[assigned.id] = assigned
        if overdue:
            row.priority = "high"
        db.add(Alert(ticket_id=row.id, phase=phase, sent_at=now, recipients=sorted(recipients)))
        for agent in recipients.values():
            create_message(
                db,
                agent,
                "support",
                title,
                f"工单 {row.ticket_no} 的{label}时限为 {duration} 分钟，请及时处理。",
                "/admin/support",
                dedupe_key=f"support:{row.id}:{phase}",
            )
    return len(rows)


def notify_due(sessions, settings, at=None):
    from .support import _sla_limits

    if not getattr(settings, "support_sla_alerts", True):
        return 0
    now = at or utcnow()
    with sessions() as db:
        db.info["settings"] = settings
        begin_development_transaction(db)
        if not operation_policy.current(db, settings).alerts:
            return 0
        agents = db.scalars(select(User).where(User.status == "active", User.role == "admin")).all()
        if not agents:
            return 0
        duty = on_duty(db, agents, now)
        recipients = {a.id: a for a in agents}
        count = 0
        for kind, minutes in zip(("first", "resolution"), _sla_limits(db), strict=True):
            for overdue in (True, False):
                count += _send(db, recipients, duty, now, kind, minutes, overdue)
        db.commit()
        return count
