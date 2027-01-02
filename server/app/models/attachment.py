"""图片附件与院校库（v0.3-d）。"""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)

from ..database import Base
from ..time import utcnow


def now():
    return utcnow()


class Attachment(Base):
    """统一图片附件：头像 avatar / 错题 mistake / 梦校相册 school / 励志 inspiration。

    本地开发落 data/uploads；生产落七牛 Kodo 私有 bucket。对象 key 形如
    avatar/3/ab12....jpg，不可猜测；访问统一走带鉴权的 view 接口。
    """

    __tablename__ = "attachments"
    __table_args__ = (
        Index("ix_attachments_location", "storage_backend", "location_tag"),
        Index("uq_attachment_mistake_upload", "uploader_id", "mistake_fingerprint", unique=True),
    )

    # Null for legacy requests and other image categories.
    mistake_fingerprint = Column(String(64))
    # Cleared in the same transaction as the first successful learning command.
    mistake_pending = Column(Boolean, default=False, server_default=false(), nullable=False)

    id = Column(Integer, primary_key=True)
    object_key = Column(String(255), unique=True, nullable=False, index=True)
    storage_backend = Column(String(12), default="local", server_default="local", nullable=False)
    # NULL on legacy objects. A backend name alone cannot identify the original store.
    location_tag = Column(String(64))
    uploader_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    biz_type = Column(String(16), nullable=False)  # avatar | mistake | school | inspiration
    content_type = Column(String(32), default="image/jpeg", server_default="image/jpeg")
    size_bytes = Column(Integer, default=0, server_default="0", nullable=False)
    width = Column(Integer, default=0, server_default="0")
    height = Column(Integer, default=0, server_default="0")
    created_at = Column(DateTime, default=now, nullable=False)
    deleted_at = Column(DateTime)


class AttachmentWrite(Base):
    """Durable, never user-visible intent for one random storage key."""

    __tablename__ = "attachment_writes"
    __table_args__ = (Index("ix_attachment_writes_location", "storage_backend", "location_tag"),)

    object_key = Column(String(255), primary_key=True)
    storage_backend = Column(String(12), nullable=False)
    location_tag = Column(String(64), nullable=False)
    retry_at = Column(DateTime, nullable=False, index=True)


class School(Base):
    """共享梦校示例及个人自建、编辑后的梦校资料。"""

    __tablename__ = "schools"

    id = Column(Integer, primary_key=True)
    __table_args__ = (UniqueConstraint("owner_id", "key", name="uq_school_owner_key"),)
    owner_id = Column(ForeignKey("users.id"), nullable=True)
    key = Column(String(40), nullable=False, index=True)
    name = Column(String(80), nullable=False)
    short = Column(String(40), default="", server_default="")
    logo_key = Column(String(255), default="", server_default="")  # 空则用前端内置校徽
    album_keys = Column(Text, default="[]", server_default="[]")  # JSON 数组，校园相册 key
    # info JSON：{cutoff, ratio, books, avg_score}，半自动维护，默认空
    info = Column(Text, default="{}", server_default="{}")
    is_builtin = Column(Boolean, default=False, server_default="0", nullable=False)
    sort_order = Column(Integer, default=0, server_default="0")
    # 内置院校风景照待补标记（第二批：新增 5 所只有校徽、风景照未到，先标待定）
    assets_pending = Column(Boolean, default=False, server_default="0", nullable=False)
    created_at = Column(DateTime, default=now, nullable=False)
    updated_at = Column(DateTime, default=now, nullable=False)


class DeletedBuiltinSchool(Base):
    """用户主动删除过的内置院校登记：补发新内置院校时跳过这些 key，
    不把用户亲手删掉的学校又塞回来。自建院校删除不记这里。"""

    __tablename__ = "deleted_builtin_schools"

    user_id = Column(ForeignKey("users.id"), primary_key=True)
    key = Column(String(40), primary_key=True)
    deleted_at = Column(DateTime, default=now, nullable=False)
