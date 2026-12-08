"""用户分群：受控规则、动态成员计算与精准触达。"""

from sqlalchemy import JSON, CheckConstraint, Column, DateTime, Integer, String, UniqueConstraint

from ..database import Base
from ..time import utcnow


def now():
    return utcnow()


class UserSegment(Base):
    __tablename__ = "user_segments"
    __table_args__ = (
        UniqueConstraint("code", name="uq_user_segment_code"),
        CheckConstraint("version >= 1", name="ck_user_segment_version"),
    )

    id = Column(Integer, primary_key=True)
    code = Column(String(48), nullable=False, index=True)
    name = Column(String(60), nullable=False)
    description = Column(String(300), nullable=False, default="", server_default="")
    rules = Column(JSON, nullable=False, default=dict)
    enabled = Column(Integer, nullable=False, default=1, server_default="1")
    version = Column(Integer, nullable=False, default=1, server_default="1")
    updated_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=now, nullable=False)
    updated_at = Column(DateTime, default=now, onupdate=now, nullable=False)
