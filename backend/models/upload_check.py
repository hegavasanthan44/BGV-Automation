"""Additive upload activity. Never stores document text, filenames or access tokens."""
from sqlalchemy import Column, String, DateTime, ForeignKey
from backend.database import Base
from backend.models.agent import now

class UploadCheck(Base):
    __tablename__ = "candidate_upload_checks"
    check_id = Column(String(36), primary_key=True)
    case_id = Column(String(50), ForeignKey("verification_cases.case_id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(String(36), nullable=True, index=True)
    expected = Column(String(200), nullable=False)
    detected = Column(String(200), nullable=False)
    filename_hint = Column(String(200), nullable=False)
    outcome = Column(String(40), nullable=False)
    created_at = Column(DateTime(timezone=True), default=now, nullable=False)

class CandidateActivity(Base):
    __tablename__ = "candidate_form_activity"
    activity_id = Column(String(36), primary_key=True)
    case_id = Column(String(50), ForeignKey("verification_cases.case_id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=now, nullable=False)
