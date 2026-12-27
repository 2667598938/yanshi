"""本地优先同步：通用学习记录 + 幂等操作日志（见 ARCHITECTURE.md 附录 A）。

- learning_records：每个用户的通用 JSON 记录，按 (user_id, id) 唯一，revision 单调递增，deleted 软删。
- learning_operations：已提交命令的指纹与结果，用于 operationId 幂等重放。
"""

import json
from datetime import UTC, datetime

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
)

from ..database import Base
from ..time import utcnow


def now():
    return utcnow()


def share_origin(context):
    """Remember the earlier of initial upload and event time, even after deletion.

    A later edit cannot convert old data into a prospective record. Existing
    databases deliberately leave this unknown until there is stronger evidence.
    """
    try:
        record = json.loads(context.get_current_parameters()["body"])
        if not isinstance(record, dict):
            return None
        local = record.get("startedAt" if record.get("type") == "session" else "createdAt")
        if local is None:
            return now()
        if type(local) is not int or local <= 0:
            return None
        return min(now(), datetime.fromtimestamp(local / 1000, UTC).replace(tzinfo=None))
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return None


class LearningRecord(Base):
    __tablename__ = "learning_records"

    user_id = Column(ForeignKey("users.id"), primary_key=True)
    id = Column(String(500), primary_key=True)
    body = Column(Text, nullable=False)  # JSON 字符串；软删时为 null 记录
    revision = Column(Integer, nullable=False, default=1, server_default="1")
    deleted = Column(Integer, nullable=False, default=0, server_default="0")  # 0 正常 1 已删
    # Never infer original creation from a recent edit to a legacy record.
    share_origin_at = Column(DateTime, default=share_origin)
    updated_at = Column(DateTime, default=now, nullable=False, index=True)


class LearningOperation(Base):
    __tablename__ = "learning_operations"
    __table_args__ = (
        Index("ix_learning_operations_refs_indexed", "user_id", "refs_indexed", "operation_id"),
    )
    refs_indexed = Column(Integer, nullable=False, server_default="0")

    user_id = Column(ForeignKey("users.id"), primary_key=True)
    operation_id = Column(String(100), primary_key=True)
    signature = Column(String(64), nullable=False)  # 命令语义内容的 sha256
    result = Column(Text, nullable=False)  # JSON：首次成功的返回，用于幂等重放
    created_at = Column(DateTime, default=now, nullable=False, index=True)


class LearningOperationRef(Base):
    """只记录正文所在的操作，不复制正文。"""

    __tablename__ = "learning_operation_refs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "operation_id"],
            ["learning_operations.user_id", "learning_operations.operation_id"],
            ondelete="CASCADE",
        ),
    )

    user_id = Column(Integer, primary_key=True)
    record_id = Column(String(500), primary_key=True)
    operation_id = Column(String(100), primary_key=True)


class LearningChange(Base):
    __tablename__ = "learning_changes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    record_id = Column(String(500), nullable=False)
    record_type = Column(String(24), nullable=True)  # 增量共享仅下发白名单类型的变更
    revision = Column(Integer, nullable=False)
