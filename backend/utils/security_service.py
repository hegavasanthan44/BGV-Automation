"""Database session validation and minimized security audit."""
from uuid import uuid4
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.database import engine
from backend.models.security import StaffAccount,StaffSession,SecurityEvent,now
from backend.utils.security_policy import staff_digest,valid_session,ROLES

def audit_row(db,action,outcome,status,actor_id=None,role="anonymous"):
    db.add(SecurityEvent(event_id=str(uuid4()),actor_id=actor_id,actor_role=role,
                        action=action,outcome=outcome,status_code=status))

def audit(action,outcome,status,actor=None):
    with Session(engine) as db:
        audit_row(db,action,outcome,status,actor["staff_id"] if actor else None,actor["role"] if actor else "anonymous")
        db.commit()

def authenticate(token):
    digest=staff_digest(token)
    if not digest:return None
    with Session(engine) as db:
        # Lock account before session consistently with CLI password reset/deactivation.
        sid=db.scalar(select(StaffSession.staff_id).where(StaffSession.token_hash==digest))
        if not sid:return None
        user=db.scalar(select(StaffAccount).where(StaffAccount.staff_id==sid).with_for_update())
        session=db.scalar(select(StaffSession).where(StaffSession.token_hash==digest).with_for_update())
        t=now()
        if not user or not session or user.role not in ROLES or not valid_session(
                t,session.expires_at,session.last_seen,session.revoked,user.active):
            return None
        session.last_seen=t
        result={"staff_id":user.staff_id,"username":user.username,"role":user.role,
                "expires_at":session.expires_at,"token_hash":digest}
        db.commit()
        return result
