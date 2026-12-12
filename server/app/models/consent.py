from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from ..database import Base


class RegistrationConsent(Base):
    __tablename__ = "registration_consents"
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    document_key = Column(String(32), primary_key=True)
    document_version = Column(String(32), primary_key=True)
    content_sha256 = Column(String(64), nullable=False)
    document_set_id = Column(String(64), nullable=False)
    accepted_at = Column(DateTime, nullable=False)
