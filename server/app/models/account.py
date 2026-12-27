from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import synonym

from ..database import Base
from ..time import utcnow


def now():
    return utcnow()


class User(Base):
    __tablename__ = "users"

    @property
    def contact_email(self):
        """旧表的非空内部标识不可用作公开联系方式。"""
        return "" if self.email.startswith("external:") else self.email

    id = Column(Integer, primary_key=True)
    email = Column(String(254), unique=True, nullable=False)
    phone = Column(String(20), unique=True, nullable=True)
    password_hash = Column(String(128), nullable=False)
    nickname = Column(String(40), nullable=False)
    avatar_key = Column(String(255), default="", server_default="")
    role = Column(String(12), nullable=False, default="member")  # admin | member
    status = Column(String(20), nullable=False, default="active")  # active | banned | deleted
    status_reason = Column(String(500), default="", server_default="")

    # 学习偏好（与前端「我的」设置对应）
    target_school = Column(String(32), default="", server_default="")
    signature = Column(String(80), default="", server_default="")
    figure_id = Column(String(24), default="figure-1", server_default="figure-1")
    exam_year = Column(Integer, default=2028, server_default="2028")
    daily_goal_min = Column(Integer, default=300, server_default="300")
    exam_date = Column(String(10), default="", server_default="")  # 空则用系统配置
    # 新手引导：'' 未见过 | skipped 跳过（没学完）| done 已完成；每个账号自动弹出只有一次
    onboarding_state = Column(String(16), default="", server_default="")
    notify_enabled = Column(Boolean, default=False, server_default="0", nullable=False)
    is_private_mode = Column(Boolean, default=False, server_default="0", nullable=False)
    privacy_mode = synonym("is_private_mode")
    custom_motto = Column(String(500), nullable=False, default="", server_default="")
    schools_initialized = Column(Boolean, nullable=False, default=False, server_default="0")
    time_nodes_initialized = Column(Boolean, nullable=False, default=False, server_default="0")

    vip_until = Column(DateTime)
    vip_permanent = Column(Boolean, nullable=False, default=False, server_default="0")
    vip_expiry_notified_until = Column(DateTime)
    ai_context_turns = Column(Integer, nullable=False, default=10, server_default="10")

    token_version = Column(Integer, nullable=False, default=0, server_default="0")
    last_login_at = Column(DateTime)
    last_seen_at = Column(DateTime, index=True)
    delete_requested_at = Column(DateTime)
    created_at = Column(DateTime, default=now, nullable=False)
    deleted_at = Column(DateTime)


class RegistrationProof(Base):
    """未完成时只保留短期验证摘要，完成后同时作为协议同意与邮箱验证凭据。"""

    __tablename__ = "registration_proofs"

    intent_hash = Column(String(64), primary_key=True)
    email_hash = Column(String(64), nullable=False)
    legal_version = Column(String(64), nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True)
    confirmed_at = Column(DateTime)


class RecoveryRequest(Base):
    __tablename__ = "recovery_requests"

    id = Column(String(32), primary_key=True)
    operation = Column(String(64), unique=True, nullable=False)
    owner = Column(String(64), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    email_hash = Column(String(64), nullable=False)
    credential_hash = Column(String(64), unique=True, nullable=False)
    version = Column(Integer, nullable=False)
    reason = Column(String(32), nullable=False)
    status = Column(String(16), nullable=False)
    created_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id = Column(String(64), primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)
    revoked_at = Column(DateTime)


class Invite(Base):
    __tablename__ = "invite_codes"
    kind = Column(
        String(20),
        nullable=False,
        default="register_only",
        server_default="register_only",
    )

    id = Column(Integer, primary_key=True)
    code_hash = Column(String(64), unique=True, nullable=False)
    hint = Column(String(16), nullable=False, default="")
    created_by = Column(ForeignKey("users.id"), nullable=False)
    used_by = Column(ForeignKey("users.id"), nullable=True)
    remark = Column(String(200), default="", server_default="")
    vip_days = Column(Integer, nullable=False, default=0, server_default="0")
    expires_at = Column(DateTime)
    used_at = Column(DateTime)
    revoked_at = Column(DateTime)
    created_at = Column(DateTime, default=now, nullable=False)


class LoginLog(Base):
    __tablename__ = "login_logs"

    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=True)
    email = Column(String(254), nullable=False, default="", server_default="")
    result = Column(String(20), nullable=False)  # success | bad_password | banned | locked
    ip = Column(String(64), default="", server_default="")
    user_agent = Column(String(300), default="", server_default="")
    created_at = Column(DateTime, default=now, nullable=False, index=True)


class UserErrorType(Base):
    """用户自定义错误类型；系统预置 6 类不落库，由前端与后端常量共用。"""

    __tablename__ = "user_error_types"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_user_error_type"),
        {"sqlite_autoincrement": True},
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(20), nullable=False)
    created_at = Column(DateTime, default=now, nullable=False)


class UserAuth(Base):
    """第三方账号绑定：微信 / QQ / 手机号。一期代码保留、开关关闭。"""

    __tablename__ = "user_auth"
    __table_args__ = (
        UniqueConstraint("provider", "provider_uid", name="uq_user_auth_provider_uid"),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    provider = Column(String(16), nullable=False)  # wechat | qq | phone
    provider_uid = Column(String(128), nullable=False)
    nickname = Column(String(40), default="", server_default="")
    avatar_url = Column(String(500), default="", server_default="")
    created_at = Column(DateTime, default=now, nullable=False)


class VipAdjustmentReceipt(Base):
    """Stable operation identifier, never the raw key or a copy of the member profile."""

    __tablename__ = "vip_adjustment_receipts"
    operation = Column(String(64), primary_key=True)
    signature = Column(String(64), nullable=False)
    actor_id = Column(ForeignKey("users.id"), nullable=False)
    user_id = Column(ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=now, nullable=False)
