"""网站装修：可发布、可回滚的主题版本。"""

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    DateTime,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)

from ..database import Base
from ..time import utcnow


def now():
    return utcnow()


class SiteThemeVersion(Base):
    __tablename__ = "site_theme_versions"
    __table_args__ = (
        UniqueConstraint("version", name="uq_site_theme_version"),
        CheckConstraint("status IN ('draft','published','archived')", name="ck_site_theme_status"),
        CheckConstraint("version >= 1", name="ck_site_theme_version_positive"),
        Index(
            "uq_site_theme_one_published",
            "status",
            unique=True,
            sqlite_where=text("status = 'published'"),
            postgresql_where=text("status = 'published'"),
        ),
    )

    id = Column(Integer, primary_key=True)
    version = Column(Integer, nullable=False)
    name = Column(String(60), nullable=False)
    status = Column(String(16), nullable=False, default="draft", server_default="draft", index=True)
    config = Column(JSON, nullable=False)
    created_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=now, nullable=False)
    updated_at = Column(DateTime, default=now, onupdate=now, nullable=False)
    published_at = Column(DateTime, nullable=True)
