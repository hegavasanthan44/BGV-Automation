"""Local automation control API. Explicit enrollment is required for every test case."""
from backend.utils.company_policy_service import require_collection_ready
import secrets
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models.agent import AgentControl, AgentEnrollment, AgentJob, now
from backend.models.db_models import VerificationCase
from backend.models.candidate_models import CandidateAccess, CandidateSubmission, CandidateDocument
from backend.models.email_log import EmailLog
from backend.models.vendor_handoff import VendorHandoff
from backend.utils.agent_policy import managed_token
from backend.utils.agent_service import SECRET, get_control, configured_recipient, link_for, email_ready
from backend.utils.candidate_security import token_digest
from backend.utils import role_email_service as roles
from backend.utils.gmail_service import sending_enabled, token_path

router = APIRouter(prefix="/agent", tags=["Autonomous agent - fictional test only"])

class EnrollmentRequest(BaseModel):
    synthetic_only: bool = False
    auto_email: bool = False
    role_routing: bool = False
    role_inboxes: dict[str,str] | None = None
    confirm_test_inbox: bool = False
    auto_gemini: bool = False
    confirm_replace_link: bool = False
    reminder_minutes: int = Field(default=1440, ge=1, le=10080)

class Toggle(BaseModel):
    enabled: bool
    confirm: bool = False

@router.get("/status")
def status(db: Session = Depends(get_db)):
    c = get_control(db)
    counts = dict(db.execute(select(AgentJob.state, func.count()).group_by(AgentJob.state)).all())
    rows = db.scalars(select(AgentEnrollment).order_by(AgentEnrollment.created_at.desc())).all()
    result = {"enabled": c.enabled, "heartbeat": c.heartbeat,
              "worker_recent": bool(c.heartbeat and now() - c.heartbeat < timedelta(minutes=2)),
              "counts": counts, "recipient": configured_recipient(),
              "gmail_enabled": sending_enabled(), "gmail_token_found": token_path().is_file(),
              "enrollments": [{"case_id":e.case_id,"enabled":e.enabled,"email_allowed":e.email_allowed,
                  "gemini_allowed":e.gemini_allowed,"reminder_minutes":e.reminder_minutes,
                  "approved_recipient":e.approved_recipient,"managed_link":bool(e.link_nonce),
                  "routing":roles.safe_status(db,e.case_id), "email_ready":email_ready(e,db), "link_state":("Valid" if link_for(db,e) else "Missing / expired / replaced")
                  if e.link_nonce else "Not managed"} for e in rows]}
    db.commit()
    return result

@router.post("/control")
def control(req: Toggle, db: Session = Depends(get_db)):
    if req.enabled and not req.confirm:
        raise HTTPException(400, "Confirm starting fictional automation.")
    row = get_control(db)
    row.enabled = req.enabled
    db.commit()
    return {"enabled": req.enabled}

@router.post("/cases/{cid}/enroll", status_code=201)
def enroll(cid: str, req: EnrollmentRequest, db: Session = Depends(get_db)):
    if not req.synthetic_only:
        raise HTTPException(400, "Confirm fictional case and documents only.")
    case = db.scalar(select(VerificationCase).where(VerificationCase.case_id == cid).with_for_update())
    if case is None:
        raise HTTPException(404, "Case not found.")
    require_collection_ready(db, case)
    if db.get(AgentEnrollment, cid):
        raise HTTPException(409, "Case is already enrolled. Its approved policy cannot be changed here.")
    existing_handoff = db.get(VendorHandoff, cid)
    if existing_handoff and existing_handoff.stage in ("Handoff recorded","Response received"):
        raise HTTPException(409, "Case already handed off. Choose an active fictional case.")
    sub = db.get(CandidateSubmission, cid)
    recipient = nonce = None
    if req.role_routing and (not req.auto_email or not req.confirm_test_inbox or not req.role_inboxes):
        raise HTTPException(400,"Confirm all three owned test role inboxes and automatic email.")
    if req.auto_email:
        if req.role_routing:
            try:recipient=roles.bind(db,case,req.role_inboxes)
            except ValueError as exc:raise HTTPException(409,str(exc)) from None
        else:recipient = configured_recipient()
        if not req.confirm_test_inbox or not recipient or not sending_enabled() or not token_path().is_file():
            raise HTTPException(400, "An owned test inbox, Gmail sending enabled and local OAuth token are required.")
        if not (sub and sub.submitted_at):
            # Hash-only legacy links cannot be recovered. Rotate only an untouched draft with explicit consent.
            doc = db.scalar(select(CandidateDocument.document_id).where(CandidateDocument.case_id == cid).limit(1))
            sent = db.scalar(select(EmailLog.email_id).where(EmailLog.case_id == cid,
                             EmailLog.event.in_(["invitation","missing_reminder"])).limit(1))
            if sub or doc or sent or not req.confirm_replace_link:
                raise HTTPException(409, "For automatic invitation, enroll a new untouched case and authorize replacing the original link.")
            nonce = secrets.token_hex(24)
            try:
                token = managed_token(SECRET.read_bytes(), cid, nonce)
            except (OSError, ValueError):
                raise HTTPException(503, "Run python -m scripts.init_agent_secret before enrollment.")
            access = db.get(CandidateAccess, cid)
            if not access:
                access = CandidateAccess(case_id=cid)
                db.add(access)
            access.token_hash = token_digest(token)
            access.created_at = now()
            access.expires_at = now() + timedelta(days=7)
    row = AgentEnrollment(case_id=cid, enabled=True, email_allowed=req.auto_email,
                          gemini_allowed=req.auto_gemini, approved_recipient=recipient,
                          link_nonce=nonce, reminder_minutes=req.reminder_minutes)
    db.add(row)
    db.commit()
    return {"case_id": cid, "enrolled": True, "managed_link": bool(nonce)}

@router.post("/cases/{cid}/toggle")
def toggle(cid: str, req: Toggle, db: Session = Depends(get_db)):
    if req.enabled and not req.confirm:
        raise HTTPException(400, "Confirm fictional case before resuming.")
    row = db.get(AgentEnrollment, cid)
    if row is None:
        raise HTTPException(404, "Case not enrolled.")
    row.enabled = req.enabled
    db.commit()
    return {"enabled": req.enabled}

@router.get("/jobs")
def jobs(case_id: str | None = None, db: Session = Depends(get_db)):
    q = select(AgentJob)
    if case_id:
        q = q.where(AgentJob.case_id == case_id)
    rows = db.scalars(q.order_by(AgentJob.created_at.desc()).limit(200)).all()
    return {"jobs":[{"job_id":r.job_id,"case_id":r.case_id,"action":r.action,"state":r.state,
                    "attempts":r.attempts,"detail":r.detail,"due_at":r.due_at,
                    "created_at":r.created_at,"updated_at":r.updated_at} for r in rows]}
# PHASE12_INTEGRATION
# PHASE18_INTEGRATION
