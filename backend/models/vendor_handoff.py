from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, LargeBinary, String, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from backend.database import Base

def now():
    return datetime.now(timezone.utc)

class VendorHandoff(Base):
    __tablename__ = "vendor_handoffs"
    case_id = Column(String(50), ForeignKey("verification_cases.case_id", ondelete="CASCADE"), primary_key=True)
    stage = Column(String(40), nullable=False)
    fingerprint = Column(String(64), nullable=False)
    manifest = Column(JSONB, nullable=False)
    checks = Column(JSONB, nullable=False)
    vendor_reference = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=now, nullable=False)

class VendorEvent(Base):
    __tablename__ = "vendor_events"
    event_id = Column(String(36), primary_key=True)
    case_id = Column(String(50), ForeignKey("vendor_handoffs.case_id", ondelete="CASCADE"), nullable=False, index=True)
    event = Column(String(50), nullable=False)
    details = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), default=now, nullable=False)

class VendorReport(Base):
    __tablename__ = "vendor_reports"
    __table_args__ = (UniqueConstraint("case_id", "sha256", name="uq_vendor_report_hash"),)
    report_id = Column(String(36), primary_key=True)
    case_id = Column(String(50), ForeignKey("vendor_handoffs.case_id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(150), nullable=False)
    sha256 = Column(String(64), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    content = Column(LargeBinary, nullable=False)
    created_at = Column(DateTime(timezone=True), default=now, nullable=False)
