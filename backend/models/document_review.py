from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from backend.database import Base

class DocumentReview(Base):
    __tablename__ = "document_reviews"
    document_id = Column(String(36), ForeignKey("candidate_documents.document_id", ondelete="CASCADE"), primary_key=True)
    case_id = Column(String(50), ForeignKey("verification_cases.case_id", ondelete="CASCADE"), nullable=False, index=True)
    result = Column(JSONB, nullable=False)
    reviewed_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
