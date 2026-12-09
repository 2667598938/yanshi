"""帮助中心：分类、文章、发布状态与文章反馈。"""

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from ..database import Base
from ..time import utcnow


def now():
    return utcnow()


class HelpCategory(Base):
    __tablename__ = "help_categories"
    __table_args__ = (UniqueConstraint("slug", name="uq_help_category_slug"),)

    id = Column(Integer, primary_key=True)
    name = Column(String(40), nullable=False)
    slug = Column(String(48), nullable=False, index=True)
    icon = Column(String(32), nullable=False, default="", server_default="")
    description = Column(String(200), nullable=False, default="", server_default="")
    sort_order = Column(Integer, nullable=False, default=0, server_default="0")
    enabled = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime, default=now, nullable=False)
    updated_at = Column(DateTime, default=now, onupdate=now, nullable=False)


class HelpArticle(Base):
    __tablename__ = "help_articles"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_help_article_slug"),
        CheckConstraint("status IN ('draft','published')", name="ck_help_article_status"),
        CheckConstraint("views >= 0", name="ck_help_article_views"),
    )

    id = Column(Integer, primary_key=True)
    category_id = Column(ForeignKey("help_categories.id"), nullable=False, index=True)
    title = Column(String(120), nullable=False)
    slug = Column(String(64), nullable=False, index=True)
    summary = Column(String(240), nullable=False, default="", server_default="")
    content = Column(Text, nullable=False)
    tags = Column(JSON, nullable=False, default=list)
    status = Column(String(12), nullable=False, default="draft", server_default="draft", index=True)
    featured = Column(Integer, nullable=False, default=0, server_default="0")
    sort_order = Column(Integer, nullable=False, default=0, server_default="0")
    views = Column(Integer, nullable=False, default=0, server_default="0")
    published_at = Column(DateTime)
    created_at = Column(DateTime, default=now, nullable=False)
    updated_at = Column(DateTime, default=now, onupdate=now, nullable=False)


class HelpFeedback(Base):
    __tablename__ = "help_feedback"
    __table_args__ = (
        CheckConstraint("helpful IN (0,1)", name="ck_help_feedback_helpful"),
        CheckConstraint("status IN ('open','handled','ignored')", name="ck_help_feedback_status"),
        UniqueConstraint("article_id", "user_id", name="uq_help_feedback_article_user"),
    )

    id = Column(Integer, primary_key=True)
    article_id = Column(ForeignKey("help_articles.id"), nullable=False, index=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    helpful = Column(Integer, nullable=False)
    comment = Column(String(500), nullable=False, default="", server_default="")
    status = Column(String(12), nullable=False, default="open", server_default="open", index=True)
    admin_note = Column(String(500), nullable=False, default="", server_default="")
    handled_by = Column(ForeignKey("users.id"), nullable=True)
    handled_at = Column(DateTime)
    created_at = Column(DateTime, default=now, nullable=False)
