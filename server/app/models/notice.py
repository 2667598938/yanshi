"""定向公告：后台发布、目标人群、站内消息送达与阅读统计。"""

from sqlalchemy import (
    JSON,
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


def now():
    return utcnow()


class Notice(Base):
    __tablename__ = "notices"
    __table_args__ = (
        CheckConstraint("status IN ('draft','published','revoked')", name="ck_notice_status"),
        CheckConstraint(
            "audience IN ('all','user','vip','new_user','segment')", name="ck_notice_audience"
        ),
        CheckConstraint(
            "kind IN ('system','update','maintenance','urgent','security','marketing','benefit','support','custom')",
            name="ck_notice_kind",
        ),
        CheckConstraint("priority >= 0", name="ck_notice_priority"),
        CheckConstraint("version >= 1", name="ck_notice_version"),
    )

    id = Column(Integer, primary_key=True)
    title = Column(String(100), nullable=False)
    content = Column(Text, nullable=False)
    content_format = Column(String(12), nullable=False, default="plain", server_default="plain")
    kind = Column(String(20), nullable=False, default="system", server_default="system")
    priority = Column(Integer, nullable=False, default=0, server_default="0")
    audience = Column(String(16), nullable=False, default="all", server_default="all")
    audience_value = Column(JSON, nullable=False, default=list)
    placements = Column(JSON, nullable=False, default=list)
    image_key = Column(String(255), nullable=False, default="", server_default="")
    link = Column(String(200), nullable=False, default="", server_default="")
    button_label = Column(String(40), nullable=False, default="", server_default="")
    status = Column(String(16), nullable=False, default="draft", server_default="draft", index=True)
    inbox_state = Column(String(12), nullable=False, default="pending", server_default="pending")
    starts_at = Column(DateTime, nullable=True)
    ends_at = Column(DateTime, nullable=True)
    pinned = Column(Integer, nullable=False, default=0, server_default="0")
    force = Column(Integer, nullable=False, default=0, server_default="0")
    version = Column(Integer, nullable=False, default=1, server_default="1")
    created_by = Column(ForeignKey("users.id"), nullable=True)
    published_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=now, nullable=False)
    updated_at = Column(DateTime, default=now, onupdate=now, nullable=False)
