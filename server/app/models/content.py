"""资料区：网盘资料、点赞、收藏。"""
from sqlalchemy import (Boolean, Column, DateTime, ForeignKey, Integer, String, Text,
                        UniqueConstraint)
from ..database import Base
from ..time import utcnow


def now():
    return utcnow()


class Resource(Base):
    __tablename__ = 'resources'

    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey('users.id'), nullable=False, index=True)
    title = Column(String(80), nullable=False)
    url = Column(String(600), nullable=False)
    code = Column(String(20), default='', server_default='')
    category = Column(String(20), default='', server_default='', index=True)
    intro = Column(String(300), default='', server_default='')
    review_status = Column(String(12), nullable=False, default='pending', server_default='pending')
    revision = Column(Integer, nullable=False, default=1, server_default='1')
    # P5 精品资料：is_premium 只有经现有资源审核流批准后才为 True；
    # premium_requested 是发布者申请精品的标记，审核前不对外生效。
    is_premium = Column(Boolean, nullable=False, default=False, server_default='0')
    premium_requested = Column(Boolean, nullable=False, default=False, server_default='0')
    approved_snapshot = Column(Text, nullable=True)
    review_note = Column(String(500), nullable=False, default='', server_default='')
    reviewed_by = Column(ForeignKey('users.id'), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    personal_note = Column(String(1000), nullable=False, default='', server_default='')
    created_at = Column(DateTime, default=now, nullable=False, index=True)
    updated_at = Column(DateTime, default=now, nullable=False)
    deleted_at = Column(DateTime, nullable=True)


class ResourceLike(Base):
    __tablename__ = 'resource_likes'
    __table_args__ = (UniqueConstraint('resource_id', 'user_id', name='uq_resource_like'),)

    id = Column(Integer, primary_key=True)
    resource_id = Column(ForeignKey('resources.id'), nullable=False, index=True)
    user_id = Column(ForeignKey('users.id'), nullable=False, index=True)
    created_at = Column(DateTime, default=now, nullable=False)


class ResourceFavorite(Base):
    __tablename__ = 'resource_favorites'
    __table_args__ = (
        UniqueConstraint('resource_id', 'user_id', name='uq_resource_favorite'),
    )

    id = Column(Integer, primary_key=True)
    resource_id = Column(ForeignKey('resources.id'), nullable=False, index=True)
    user_id = Column(ForeignKey('users.id'), nullable=False, index=True)
    active = Column(Boolean, nullable=False, default=True, server_default='1')
    revision = Column(Integer, nullable=False, default=1, server_default='1')
    created_at = Column(DateTime, default=now, nullable=False)
