from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, String
from backend.database import Base

class EmailLog(Base):
    __tablename__ = "email_logs"
    email_id = Column(String(36), primary_key=True)
    case_id = Column(String(50), ForeignKey("verification_cases.case_id", ondelete="CASCADE"),
                     nullable=False, index=True)
    event = Column(String(40), nullable=False)
    recipient = Column(String(255), nullable=False)
    subject = Column(String(200), nullable=False)
    dedupe_key = Column(String(64), nullable=False, unique=True)
    status = Column(String(40), nullable=False)
    gmail_message_id = Column(String(150), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
