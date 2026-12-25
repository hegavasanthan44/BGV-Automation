"""Staff-only sessions. No public account registration or hard-coded passwords."""
from datetime import timedelta
from fastapi import APIRouter,Depends,HTTPException,Request
from pydantic import BaseModel,Field,SecretStr
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models.security import StaffAccount,StaffSession,SecurityEvent,LoginThrottle,now
from backend.utils.security_policy import password_hash,password_matches,new_session,staff_digest,ABSOLUTE_TTL
from backend.utils.security_service import audit_row

router=APIRouter(prefix="/auth",tags=["Staff authentication"])
# Dummy hash ensures unknown users run the same expensive password check.
DUMMY="scrypt-v1$"+("00"*16)+"$"+("00"*32)
class Credentials(BaseModel):
    username:str=Field(min_length=1,max_length=64)
    password:SecretStr=Field(min_length=1,max_length=128)

@router.post("/login")
def login(req:Credentials,db:Session=Depends(get_db)):
    t=now()
    # Database-wide localhost login budget; serializes checks and limits resource abuse.
    db.execute(insert(LoginThrottle).values(id=1,window_start=t,attempts=0).on_conflict_do_nothing(index_elements=["id"]))
    limit=db.scalar(select(LoginThrottle).where(LoginThrottle.id==1).with_for_update())
    if t>=limit.window_start+timedelta(minutes=1):
        limit.window_start=t;limit.attempts=0
    if limit.attempts>=20:
        db.rollback()
        raise HTTPException(429,"Too many login attempts. Try again in one minute.",headers={"Retry-After":"60"})
    limit.attempts+=1
    user=db.scalar(select(StaffAccount).where(StaffAccount.username==req.username.strip().casefold()).with_for_update())
    password=req.password.get_secret_value()
    locked=bool(user and user.locked_until and user.locked_until>t)
    match=password_matches(password,user.password_hash if user and user.active and not locked else DUMMY)
    if not user or not user.active or locked or not match:
        if user and user.active and not locked:
            if user.locked_until and user.locked_until<=t:user.failed_attempts=0;user.locked_until=None
            user.failed_attempts+=1
            if user.failed_attempts>=5:user.locked_until=t+timedelta(minutes=10)
        audit_row(db,"login","denied",401,user.staff_id if user else None,user.role if user else "anonymous")
        db.commit()
        raise HTTPException(401,"Invalid credentials or account temporarily unavailable.")
    user.failed_attempts=0;user.locked_until=None
    token=new_session();expires=t+ABSOLUTE_TTL
    db.add(StaffSession(token_hash=staff_digest(token),staff_id=user.staff_id,created_at=t,
                       expires_at=expires,last_seen=t,revoked=False))
    audit_row(db,"login","allowed",200,user.staff_id,user.role)
    db.commit()
    return {"access_token":token,"token_type":"bearer","username":user.username,"role":user.role,"expires_at":expires}

@router.get("/me")
def me(request:Request):
    actor=request.state.staff
    return {k:actor[k] for k in ("username","role","expires_at")}

@router.post("/logout")
def logout(request:Request,db:Session=Depends(get_db)):
    actor=request.state.staff
    session=db.get(StaffSession,actor["token_hash"])
    if session:session.revoked=True
    audit_row(db,"session_revoked","allowed",200,actor["staff_id"],actor["role"])
    db.commit()
    return {"logged_out":True}

@router.get("/audit")
def history(db:Session=Depends(get_db)):
    rows=db.scalars(select(SecurityEvent).order_by(SecurityEvent.created_at.desc(),SecurityEvent.event_id.desc()).limit(200))
    return {"events":[{"time":r.created_at,"actor_id":r.actor_id,"role":r.actor_role,
        "action":r.action,"outcome":r.outcome,"status":r.status_code} for r in rows]}
