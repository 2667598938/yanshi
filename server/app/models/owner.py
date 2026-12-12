"""Separate staff namespace. There is deliberately no users FK or implicit member-role mapping."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)

from ..database import Base


class OwnerPrincipal(Base):
    __tablename__ = "owner_principals"
    __table_args__ = (UniqueConstraint("issuer", "subject", name="uq_owner_identity"),)
    id = Column(String(36), primary_key=True)
    issuer = Column(String(180), nullable=False)
    subject = Column(String(180), nullable=False)
    role = Column(String(32), nullable=False)
    active = Column(Boolean, nullable=False, default=False)
    auth_epoch = Column(Integer, nullable=False)


class OwnerSession(Base):
    __tablename__ = "owner_sessions"
    digest = Column(String(64), primary_key=True)
    principal_id = Column(ForeignKey("owner_principals.id"), nullable=False, index=True)
    auth_epoch = Column(Integer, nullable=False)
    issued_at = Column(DateTime, nullable=False)
    mfa_verified_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=False)
    revoked_at = Column(DateTime, nullable=True)


class OwnerActionGrant(Base):
    __tablename__ = "owner_action_grants"
    principal_id = Column(ForeignKey("owner_principals.id"), primary_key=True)
    action = Column(String(64), primary_key=True)


class OwnerSessionAudit(Base):
    """Dedicated owner subject, no session credential, address or arbitrary detail."""

    __tablename__ = "owner_session_audit"
    __table_args__ = (
        CheckConstraint("action = 'session.logout'", name="ck_owner_session_audit_action"),
        CheckConstraint("result = 'revoked'", name="ck_owner_session_audit_result"),
    )
    id = Column(Integer, primary_key=True)
    principal_id = Column(ForeignKey("owner_principals.id"), nullable=False)
    action = Column(String(32), nullable=False)
    result = Column(String(16), nullable=False)
    occurred_at = Column(DateTime, nullable=False)
