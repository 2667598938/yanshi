"""Independent Owner identities. No foreign key or implicit link to learner users."""
from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, Text
from ..database import Base
from ..time import utcnow


class AdminPrincipal(Base):
    __tablename__ = 'admin_principals'
    id = Column(String(32), primary_key=True)
    username = Column(String(80), unique=True, nullable=False)
    password_hash = Column(String(128), nullable=False)
    totp_cipher = Column(Text, nullable=False)
    last_totp_counter = Column(Integer, nullable=False, default=-1)
    credential_version = Column(Integer, nullable=False, default=0)
    status = Column(String(20), nullable=False, default='active')
    created_at = Column(DateTime, nullable=False, default=utcnow)


class AdminSession(Base):
    __tablename__ = 'admin_sessions'
    id = Column(String(32), primary_key=True)
    principal_id = Column(ForeignKey('admin_principals.id'), nullable=False, index=True)
    token_digest = Column(String(64), unique=True, nullable=False)
    credential_version = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    mfa_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    revoked_at = Column(DateTime)
    device_label = Column(String(120), nullable=False)


class AdminSecurityEvent(Base):
    __tablename__ = 'admin_security_events'
    id = Column(String(32), primary_key=True)
    principal_id = Column(ForeignKey('admin_principals.id'), nullable=False, index=True)
    action = Column(String(80), nullable=False)
    audit_log_id = Column(ForeignKey('audit_logs.id'), nullable=True)
    session_id = Column(String(32))
    created_at = Column(DateTime, nullable=False, default=utcnow)
