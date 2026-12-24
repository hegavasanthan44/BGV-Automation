from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from backend.database import Base

class WorkflowRun(Base):
    __tablename__ = "workflow_runs"
    run_id = Column(String(36), primary_key=True)
    case_id = Column(String(50), ForeignKey("verification_cases.case_id", ondelete="CASCADE"),
                     nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    status = Column(String(50), nullable=False)
    report = Column(JSONB, nullable=False)
