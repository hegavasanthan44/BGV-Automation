"""Additive Phase 10 tables. Existing case, workflow, handoff and email tables are retained."""
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from backend.database import Base
from backend.models.vendor_handoff import now

class ClosureCase(Base):
    __tablename__ = "closure_cases"
    case_id = Column(String(50), ForeignKey("verification_cases.case_id", ondelete="CASCADE"), primary_key=True)
    test_to = Column(String(255), nullable=False)
    test_cc = Column(String(255), nullable=False)
    grant_id = Column(String(36), nullable=True, unique=True)
    token_hash = Column(String(64), nullable=True, unique=True)
    fingerprint = Column(String(64), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    revoked = Column(Boolean, nullable=False, default=False)
    items = Column(JSONB, nullable=False, default=list)
    signed_report_id = Column(String(36), ForeignKey("vendor_reports.report_id"), nullable=True)
    closed_at = Column(DateTime(timezone=True), nullable=True)
    closed_by = Column(String(64), nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=now)

class ClosureEmailCC(Base):
    __tablename__ = "closure_email_cc"
    email_id = Column(String(36), ForeignKey("email_logs.email_id", ondelete="CASCADE"), primary_key=True)
    cc = Column(String(255), nullable=False)
