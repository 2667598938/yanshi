from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)

from ..database import Base
from ..time import utcnow


class SessionFact(Base):
    __tablename__ = "session_facts"
    __table_args__ = (
        CheckConstraint("started_at >= 1767225600000", name="ck_session_start"),
        CheckConstraint("ended_at >= started_at", name="ck_session_interval"),
        CheckConstraint("actual_sec >= 0 AND actual_sec <= 10800", name="ck_session_duration"),
    )
    user_id = Column(ForeignKey("users.id"), primary_key=True)
    record_id = Column(String(500), primary_key=True)
    started_at = Column(BigInteger, nullable=False)
    ended_at = Column(BigInteger, nullable=False)
    actual_sec = Column(Integer, nullable=False)
    study_date = Column(String(10), nullable=False)
    conflict = Column(Boolean, nullable=False, default=False, server_default="0")


class TimerLease(Base):
    __tablename__ = "timer_leases"
    user_id = Column(ForeignKey("users.id"), primary_key=True)
    session_id = Column(String(100), nullable=False)
    device_id = Column(String(80), nullable=False)
    started_at = Column(BigInteger, nullable=False)
    detail = Column(Text, nullable=False, default="{}")
    expires_at = Column(DateTime, nullable=False, default=utcnow)


class StrictExam(Base):
    """纸笔严格模考只持有本人的答题稿，不产生计分或专注事实。"""

    __tablename__ = "strict_exams"
    user_id = Column(ForeignKey("users.id"), primary_key=True)
    attempt_id = Column(String(64), primary_key=True)
    year = Column(Integer, nullable=False)
    subject = Column(String(100), nullable=False)
    started_at = Column(DateTime, nullable=False)
    deadline = Column(DateTime, nullable=False)
    sealed_at = Column(DateTime)
    writer = Column(String(64), nullable=False)
    revision = Column(Integer, nullable=False)
    answer = Column(Text, nullable=False)
    receipts = Column(Text, nullable=False)
