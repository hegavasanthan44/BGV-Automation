"""Separate, immutable approval identity for original-document vendor sharing."""
from sqlalchemy import Column, DateTime, ForeignKey, String
from backend.database import Base
from backend.models.vendor_handoff import now

class OriginalVendorGrant(Base):
    __tablename__ = "original_vendor_grants"
    case_id = Column(String(50), ForeignKey("verification_cases.case_id", ondelete="CASCADE"), primary_key=True)
    grant_id = Column(String(36), nullable=False, unique=True)
    fingerprint = Column(String(64), nullable=False)
    vendor = Column(String(100), nullable=False)
    recipient = Column(String(255), nullable=False)
    approved_by = Column(String(64), nullable=False)
    authority_reference = Column(String(200), nullable=False)
    review_note = Column(String(500), nullable=False)
    code_hash = Column(String(64), nullable=False)
    approved_at = Column(DateTime(timezone=True), nullable=False, default=now)
