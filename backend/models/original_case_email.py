"""Explicit authorization of the saved contacts for a new original-document case."""
from sqlalchemy import Column, DateTime, ForeignKey, String
from backend.database import Base
from backend.models.agent import now

class OriginalCaseEmailRoute(Base):
    __tablename__ = "original_case_email_routes"
    case_id = Column(String(50), ForeignKey("verification_cases.case_id", ondelete="CASCADE"), primary_key=True)
    fingerprint = Column(String(64), nullable=False)
    approved_by = Column(String(64), nullable=False)
    authority_reference = Column(String(200), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
