from datetime import datetime,timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from backend.database import Base

def now():return datetime.now(timezone.utc)

class StaffAccount(Base):
    __tablename__="staff_accounts"
    staff_id=Column(String(36),primary_key=True)
    username=Column(String(64),unique=True,nullable=False,index=True)
    role=Column(String(20),nullable=False)
    password_hash=Column(String(160),nullable=False)
    active=Column(Boolean,nullable=False,default=True)
    failed_attempts=Column(Integer,nullable=False,default=0)
    locked_until=Column(DateTime(timezone=True),nullable=True)
    created_at=Column(DateTime(timezone=True),nullable=False,default=now)

class StaffSession(Base):
    __tablename__="staff_sessions"
    token_hash=Column(String(64),primary_key=True)
    staff_id=Column(String(36),ForeignKey("staff_accounts.staff_id",ondelete="CASCADE"),nullable=False,index=True)
    created_at=Column(DateTime(timezone=True),nullable=False,default=now)
    expires_at=Column(DateTime(timezone=True),nullable=False)
    last_seen=Column(DateTime(timezone=True),nullable=False)
    revoked=Column(Boolean,nullable=False,default=False)

class SecurityEvent(Base):
    __tablename__="security_events"
    event_id=Column(String(36),primary_key=True)
    created_at=Column(DateTime(timezone=True),nullable=False,default=now,index=True)
    actor_id=Column(String(36),nullable=True)
    actor_role=Column(String(20),nullable=False)
    action=Column(String(60),nullable=False)
    outcome=Column(String(30),nullable=False)
    status_code=Column(Integer,nullable=False)

class LoginThrottle(Base):
    __tablename__="staff_login_throttle"
    id=Column(Integer,primary_key=True)
    window_start=Column(DateTime(timezone=True),nullable=False,default=now)
    attempts=Column(Integer,nullable=False,default=0)
