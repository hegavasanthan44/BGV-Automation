"""Additive private HR annotation journal. Does not alter document reviews."""
from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, String, Index
from backend.database import Base

class HRComparisonReview(Base):
    __tablename__ = "hr_comparison_reviews"
    event_id = Column(String(36), primary_key=True)
    case_id = Column(String(50), ForeignKey("verification_cases.case_id",ondelete="CASCADE"), nullable=False)
    # Deliberately not a document FK: a replaced document's annotation remains in history.
    document_id = Column(String(36), nullable=False)
    evidence_key = Column(String(64), nullable=False)
    field = Column(String(40), nullable=False)
    decision = Column(String(40), nullable=False)
    outcome = Column(String(100), nullable=False)
    comment = Column(String(1000), nullable=False)
    reviewer_id = Column(String(36), nullable=False)
    reviewer_name = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False,default=lambda:datetime.now(timezone.utc))
    __table_args__=(Index("ix_hr_cmp_case_doc_time","case_id","document_id","created_at"),
                    Index("ix_hr_cmp_current_field","case_id","document_id","evidence_key","field"))
