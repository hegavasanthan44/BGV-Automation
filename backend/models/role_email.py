"""Immutable role-routing authorization, additive PostgreSQL table."""
from sqlalchemy import Column,DateTime,ForeignKey,String
from sqlalchemy.dialects.postgresql import JSONB
from backend.database import Base
from backend.models.agent import now

class RoleEmailRoute(Base):
    __tablename__="role_email_routes"
    case_id=Column(String(50),ForeignKey("verification_cases.case_id",ondelete="CASCADE"),primary_key=True)
    routes=Column(JSONB,nullable=False)
    fingerprint=Column(String(64),nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,default=now)
