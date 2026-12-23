from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Integer, LargeBinary, String
from sqlalchemy.dialects.postgresql import JSONB
from backend.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class CandidateAccess(Base):
    __tablename__ = "candidate_access"

    case_id = Column(
        String(50), ForeignKey("verification_cases.case_id", ondelete="CASCADE"),
        primary_key=True
    )
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class CandidateSubmission(Base):
    __tablename__ = "candidate_submissions"

    case_id = Column(
        String(50), ForeignKey("verification_cases.case_id", ondelete="CASCADE"),
        primary_key=True
    )
    form_data = Column(JSONB, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    submitted_at = Column(DateTime(timezone=True), nullable=True)


class CandidateDocument(Base):
    __tablename__ = "candidate_documents"

    document_id = Column(String(36), primary_key=True)
    case_id = Column(
        String(50), ForeignKey("verification_cases.case_id", ondelete="CASCADE"),
        nullable=False, index=True
    )
    document_type = Column(String(150), nullable=False)
    filename = Column(String(180), nullable=False)
    extension = Column(String(8), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    sha256 = Column(String(64), nullable=False)
    # Binary content is stored in PostgreSQL for the local prototype.
    # Listing endpoints explicitly select metadata, not this binary column.
    content = Column(LargeBinary, nullable=False)
    uploaded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
