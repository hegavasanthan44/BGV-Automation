"""Additive history table: retain the superseded document bytes, review and vendor snapshot."""
from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, LargeBinary, String, text
from sqlalchemy.dialects.postgresql import JSONB
from backend.database import Base
from backend.models.vendor_handoff import now

class DocumentCorrection(Base):
    __tablename__="document_corrections"
    __table_args__=(Index("uq_correction_open_case","case_id",unique=True,
                          postgresql_where=text("state = 'Requested'")),)
    request_id=Column(String(36),primary_key=True)
    case_id=Column(String(50),ForeignKey("verification_cases.case_id",ondelete="CASCADE"),nullable=False,index=True)
    state=Column(String(20),nullable=False,default="Requested")
    reason=Column(String(500),nullable=False)
    document_id=Column(String(36),nullable=False)
    document_type=Column(String(150),nullable=False)
    original_filename=Column(String(180),nullable=False)
    original_sha256=Column(String(64),nullable=False)
    original_content=Column(LargeBinary,nullable=False)
    original_review=Column(JSONB,nullable=True)
    prior_snapshot=Column(JSONB,nullable=False)
    requested_by=Column(String(64),nullable=False)
    token_hash=Column(String(64),nullable=False,unique=True)
    expires_at=Column(DateTime(timezone=True),nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,default=now)
    replaced_at=Column(DateTime(timezone=True),nullable=True)
    replacement_document_id=Column(String(36),nullable=True)
    replacement_filename=Column(String(180),nullable=True)
    replacement_sha256=Column(String(64),nullable=True)
