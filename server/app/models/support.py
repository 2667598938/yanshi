"""客服工单：用户提交、后台回复、内部备注与状态流转。"""

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from ..database import Base
from ..time import utcnow


def now():
    return utcnow()


class SupportTicket(Base):
    __tablename__ = "support_tickets"
    __table_args__ = (
        UniqueConstraint("ticket_no", name="uq_support_ticket_no"),
        CheckConstraint(
            "category IN ('account', 'learning', 'ai', 'payment', 'membership', 'other')",
            name="ck_support_ticket_category",
        ),
        CheckConstraint("priority IN ('low', 'normal', 'high')", name="ck_support_ticket_priority"),
        CheckConstraint(
            "status IN ('open', 'processing', 'waiting_user', 'resolved', 'closed')",
            name="ck_support_ticket_status",
        ),
        CheckConstraint(
            "rating IS NULL OR (rating >= 1 AND rating <= 5)",
            name="ck_support_ticket_rating",
        ),
        CheckConstraint(
            "follow_up_status IN ('none', 'pending', 'done')",
            name="ck_support_ticket_follow_up",
        ),
        CheckConstraint(
            "assignment_source IN ('manual', 'auto', 'reply')",
            name="ck_support_ticket_assignment_source",
        ),
    )

    id = Column(Integer, primary_key=True)
    ticket_no = Column(String(32), nullable=False, index=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    category = Column(String(16), nullable=False, default="other", server_default="other")
    subject = Column(String(120), nullable=False)
    description = Column(Text, nullable=False)
    priority = Column(String(8), nullable=False, default="normal", server_default="normal")
    status = Column(String(16), nullable=False, default="open", server_default="open", index=True)
    attachment_ids = Column(JSON, nullable=False, default=list)
    rating = Column(Integer, nullable=True)
    rating_comment = Column(String(500), nullable=False, default="", server_default="")
    rated_at = Column(DateTime, nullable=True)
    assignee_id = Column(ForeignKey("users.id"), nullable=True, index=True)
    assignment_source = Column(
        String(16), nullable=False, default="manual", server_default="manual"
    )
    follow_up_status = Column(
        String(12), nullable=False, default="none", server_default="none", index=True
    )
    follow_up_note = Column(String(500), nullable=False, default="", server_default="")
    followed_up_by = Column(ForeignKey("users.id"), nullable=True)
    followed_up_at = Column(DateTime)
    first_due = Column(DateTime)
    first_reminder = Column(DateTime)
    resolution_due = Column(DateTime)
    resolution_reminder = Column(DateTime)
    created_at = Column(DateTime, default=now, nullable=False, index=True)
    updated_at = Column(DateTime, default=now, nullable=False, onupdate=now)
    first_response_at = Column(DateTime)
    closed_at = Column(DateTime)


class SupportMessage(Base):
    __tablename__ = "support_messages"
    __table_args__ = (CheckConstraint("internal IN (0, 1)", name="ck_support_message_internal"),)

    id = Column(Integer, primary_key=True)
    ticket_id = Column(ForeignKey("support_tickets.id"), nullable=False, index=True)
    author_id = Column(ForeignKey("users.id"), nullable=False)
    body = Column(Text, nullable=False)
    attachment_ids = Column(JSON, nullable=False, default=list)
    internal = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime, default=now, nullable=False, index=True)


class SupportShift(Base):
    """客服上下班打卡；报表工时只来自这里，不拿回复天数冒充工时。"""

    __tablename__ = "support_shifts"
    __table_args__ = (Index("ix_support_shifts_admin_started", "admin_id", "started_at"),)

    id = Column(Integer, primary_key=True)
    admin_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    started_at = Column(DateTime, nullable=False, default=now)
    ended_at = Column(DateTime, nullable=True)
    note = Column(String(200), nullable=False, default="", server_default="")


class SupportSchedule(Base):
    """计划班次与实际打卡工时分开记录。"""

    __tablename__ = "support_schedules"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ck_support_schedule_time"),
        Index("ix_support_schedule_window", "admin_id", "starts_at", "ends_at"),
    )
    id = Column(Integer, primary_key=True)
    admin_id = Column(ForeignKey("users.id"), nullable=False)
    starts_at = Column(DateTime, nullable=False)
    ends_at = Column(DateTime, nullable=False)
    created_by = Column(ForeignKey("users.id"), nullable=False)
    cancelled_at = Column(DateTime)


class SupportAlert(Base):
    __tablename__ = "support_alerts"
    ticket_id = Column(ForeignKey("support_tickets.id"), primary_key=True)
    phase = Column(String(24), primary_key=True)
    sent_at = Column(DateTime, nullable=False, default=now)
    recipients = Column(JSON, nullable=False)
