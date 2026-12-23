
from sqlalchemy import Column, String, DateTime
from sqlalchemy.dialects.postgresql import JSONB
from datetime import datetime, timezone

from backend.database import Base


class VerificationCase(Base):

    __tablename__ = "verification_cases"

    case_id = Column(
        String(50),
        primary_key=True,
        index=True
    )

    candidate_name = Column(
        String(150),
        nullable=False
    )

    candidate_email = Column(
        String(255),
        nullable=False
    )

    recruiter_email = Column(
        String(255),
        nullable=False
    )

    vendor_name = Column(
        String(100),
        default="Matrix"
    )

    vendor_email = Column(
        String(255),
        nullable=False
    )

    bgv_type = Column(
        String(30),
        nullable=False
    )

    verification_checklist = Column(
        JSONB,
        nullable=False
    )

    document_checklist = Column(
        JSONB,
        nullable=False
    )

    document_status = Column(
        String(50),
        default="Pending"
    )

    vendor_status = Column(
        String(50),
        default="Not Started"
    )

    signed_report_status = Column(
        String(50),
        default="Pending"
    )

    overall_status = Column(
        String(50),
        default="Documents Pending"
    )

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )
