from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from backend.database import Base

def now():
    return datetime.now(timezone.utc)

class AgentControl(Base):
    __tablename__ = "agent_control"
    id = Column(Integer, primary_key=True)
    enabled = Column(Boolean, nullable=False, default=False)
    heartbeat = Column(DateTime(timezone=True), nullable=True)

class AgentEnrollment(Base):
    __tablename__ = "agent_enrollments"
    case_id = Column(String(50), ForeignKey("verification_cases.case_id", ondelete="CASCADE"), primary_key=True)
    enabled = Column(Boolean, nullable=False, default=True)
    email_allowed = Column(Boolean, nullable=False, default=False)
    gemini_allowed = Column(Boolean, nullable=False, default=False)
    approved_recipient = Column(String(255), nullable=True)
    link_nonce = Column(String(64), nullable=True)
    reminder_minutes = Column(Integer, nullable=False, default=1440)
    created_at = Column(DateTime(timezone=True), default=now, nullable=False)

class AgentJob(Base):
    __tablename__ = "agent_jobs"
    job_id = Column(String(36), primary_key=True)
    case_id = Column(String(50), ForeignKey("agent_enrollments.case_id", ondelete="CASCADE"), nullable=False, index=True)
    action = Column(String(40), nullable=False)
    dedupe_key = Column(String(64), nullable=False, unique=True)
    state = Column(String(40), nullable=False, default="Pending", index=True)
    attempts = Column(Integer, nullable=False, default=0)
    detail = Column(String(200), nullable=False, default="")
    due_at = Column(DateTime(timezone=True), default=now, nullable=False)
    created_at = Column(DateTime(timezone=True), default=now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=now, nullable=False)
