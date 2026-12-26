"""Additive tables; existing verification_cases schema and historical cases stay intact."""
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from backend.database import Base

def now():
    return datetime.now(timezone.utc)

class CompanyPolicyProfile(Base):
    __tablename__ = "company_policy_profiles"
    profile_id = Column(String(50), primary_key=True)
    policy = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), default=now, nullable=False)

class CaseCompanyPolicy(Base):
    __tablename__ = "case_company_policies"
    case_id = Column(String(50), ForeignKey("verification_cases.case_id", ondelete="CASCADE"), primary_key=True)
    profile_id = Column(String(50), ForeignKey("company_policy_profiles.profile_id"), nullable=False)
    snapshot = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), default=now, nullable=False)
