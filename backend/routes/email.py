"""Local, explicitly confirmed, test-recipient-only Gmail communication."""
from backend.utils.company_policy_service import require_collection_ready
import hmac
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.db_models import VerificationCase
from backend.models.candidate_models import CandidateAccess, CandidateSubmission, CandidateDocument
from backend.models.workflow_run import WorkflowRun
from backend.models.email_log import EmailLog
from backend.utils.candidate_security import token_digest, missing_documents
from backend.utils.email_content import compose, extract_local_token, email_key, preview_key, build_raw_email
from backend.utils.gmail_service import test_recipient, sending_enabled, token_path, get_service, deliver

from backend.utils.closure_cc import cc_for_case, record_cc
from backend.utils import role_email_service as roles

router = APIRouter(prefix="/email", tags=["Email communication - test only"])

class EmailRequest(BaseModel):
    event: Literal["invitation", "missing_reminder", "review_notice"]
    candidate_link: str = Field(default="", max_length=500)
    synthetic_only: bool = False

class SendRequest(EmailRequest):
    confirm_send: bool = False
    preview_fingerprint: str = Field(min_length=64, max_length=64)

def now():
    return datetime.now(timezone.utc)

def prepare(db, case_id, request):
    if not request.synthetic_only:
        raise HTTPException(400, "Confirm that this case is fictional.")
    case = db.get(VerificationCase, case_id)
    if case is None:
        raise HTTPException(404, "Case not found.")
    from backend.models.original_case_email import OriginalCaseEmailRoute
    if db.get(OriginalCaseEmailRoute,case_id):
        raise HTTPException(409, 'This case uses authorized original-case routing; manual test email is disabled.')
    require_collection_ready(db, case)
    form = db.get(CandidateSubmission, case_id)
    received = set(db.scalars(select(CandidateDocument.document_type).where(CandidateDocument.case_id == case_id)))
    missing = missing_documents(case.document_checklist, received)
    mandatory = case.document_checklist.get("mandatory", [])
    link = ""
    digest = ""
    review = None
    expiry = None
    try:
        role_route=roles.authorized_route(db,case_id,request.event)
        recipient = role_route[0] if role_route else test_recipient()
        if role_route and request.event=="review_notice":
            from backend.routes.vendor import current_manifest
            current_manifest(db,case) # do not notify stale pre-correction review
        if request.event in ("invitation", "missing_reminder"):
            if form and form.submitted_at:
                raise ValueError("This candidate already finalized the submission.")
            if request.event == "missing_reminder" and not missing:
                raise ValueError("No mandatory documents are missing.")
            token = extract_local_token(request.candidate_link)
            digest = token_digest(token)
            access = db.get(CandidateAccess, case_id)
            if (access is None or access.expires_at <= now()
                    or not hmac.compare_digest(access.token_hash, digest)):
                raise ValueError("Candidate link is expired or does not match the selected case.")
            link = "http://127.0.0.1:8502/?token=" + token
            expiry = access.expires_at
        else:
            latest = db.scalar(select(WorkflowRun).where(WorkflowRun.case_id == case_id)
                               .order_by(WorkflowRun.created_at.desc()).limit(1))
            if latest is None:
                raise ValueError("Run the LangGraph workflow before notifying the recruiter.")
            review = latest.report
        # Personalize only the candidate's explicitly authorized role-specific route.
        name = (case.candidate_name if role_route and request.event in ("invitation","missing_reminder")
                and recipient.casefold()==case.candidate_email.casefold() else None)
        subject, body = compose(request.event, case_id, case.bgv_type, mandatory, missing, link, review, name=name, expiry=expiry)
        key = email_key(case_id, request.event, recipient, digest, missing, review)
    except ValueError as error:
        raise HTTPException(400, str(error))
    cc = role_route[1] if role_route else cc_for_case(db, case_id, request.event)
    return {"recipient": recipient, "cc": cc, "subject": subject, "body": body,
            "fingerprint": preview_key(recipient, subject, body, cc),
            "dedupe_key": key}

@router.get("/config")
def config():
    try:
        recipient = test_recipient()
    except ValueError:
        recipient = None
    return {"test_recipient": recipient, "sending_enabled": sending_enabled(),
            "token_file_exists": token_path().exists(), "mode": "synthetic_test_only"}

@router.post("/cases/{case_id}/preview")
def preview(case_id: str, request: EmailRequest, db: Session = Depends(get_db)):
    p = prepare(db, case_id, request)
    existing = db.scalar(select(EmailLog).where(EmailLog.dedupe_key == p["dedupe_key"]))
    return {key: value for key, value in p.items() if key != "dedupe_key"} | {
        "duplicate_status": existing.status if existing else None, "sending_enabled": sending_enabled()}

@router.get("/cases/{case_id}/logs")
def logs(case_id: str, db: Session = Depends(get_db)):
    if db.get(VerificationCase, case_id) is None:
        raise HTTPException(404, "Case not found.")
    rows = db.scalars(select(EmailLog).where(EmailLog.case_id == case_id)
                       .order_by(EmailLog.created_at.desc()).limit(30)).all()
    from backend.models.closure import ClosureEmailCC
    cc_by_id={x.email_id:x.cc for x in db.scalars(select(ClosureEmailCC).where(ClosureEmailCC.email_id.in_([r.email_id for r in rows])))}
    return {"logs": [{"email_id": r.email_id, "event": r.event, "recipient": r.recipient,"cc":cc_by_id.get(r.email_id),
                      "subject": r.subject, "status": r.status,
                      "gmail_message_id": r.gmail_message_id, "created_at": r.created_at,
                      "updated_at": r.updated_at} for r in rows]}

@router.post("/cases/{case_id}/send", status_code=201)
def send(case_id: str, request: SendRequest, db: Session = Depends(get_db)):
    if not request.confirm_send:
        raise HTTPException(400, "Explicitly confirm the preview before sending.")
    if not sending_enabled():
        raise HTTPException(403, "Test sending is disabled in .env.")
    # Coordinate with candidate submission and token rotation, which lock the same row.
    case = db.scalar(select(VerificationCase).where(VerificationCase.case_id == case_id).with_for_update())
    if case is None:
        raise HTTPException(404, "Case not found.")
    p = prepare(db, case_id, request)
    if not hmac.compare_digest(p["fingerprint"], request.preview_fingerprint):
        raise HTTPException(409, "Preview changed; create and review a new preview.")
    if db.scalar(select(EmailLog.email_id).where(EmailLog.dedupe_key == p["dedupe_key"])):
        raise HTTPException(409, "This communication already has a send record. Check logs; do not retry blindly.")
    if db.get(roles.RoleEmailRoute,case_id) and db.scalar(select(EmailLog.email_id).where(
            EmailLog.case_id==case_id,EmailLog.event==request.event,
            EmailLog.status.in_(["Reserved","Uncertain - inspect Sent"])).limit(1)):
        raise HTTPException(409,"Inspect the previous uncertain or reserved send before further messages of this type.")
    # Prepare authorization and MIME before reserving a send; neither operation sends mail.
    try:
        service = get_service()
        raw = build_raw_email(p["recipient"], p["subject"], p["body"], cc=p.get("cc"))
    except Exception:
        raise HTTPException(503, "Gmail authorization unavailable. Run the OAuth setup or check the token.")
    # Persist a unique reservation before the irreversible provider call.
    email_id = str(uuid4())
    row = EmailLog(email_id=email_id, case_id=case_id, event=request.event,
                   recipient=p["recipient"], subject=p["subject"],
                   dedupe_key=p["dedupe_key"], status="Reserved")
    try:
        db.add(row)
        db.flush()
        record_cc(db, email_id, p.get("cc"))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Duplicate communication prevented.")
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(500, "Unable to reserve email. No send attempted.")
    # Recheck a role-bound preview after durable reservation, under the case lock.
    if db.get(roles.RoleEmailRoute,case_id):
        try:
            db.scalar(select(VerificationCase).where(VerificationCase.case_id==case_id).with_for_update())
            current=prepare(db,case_id,request)
            valid=(current["fingerprint"]==p["fingerprint"] and current["dedupe_key"]==p["dedupe_key"]
                   and sending_enabled())
        except Exception:
            db.rollback();valid=False
        if not valid:
            row=db.get(EmailLog,email_id);row.status="Cancelled";row.updated_at=now();db.commit()
            raise HTTPException(409,"Role routing or current case changed. No send attempted.")
    try:
        message_id = deliver(service, raw)
    except Exception:
        # A network error may have occurred after provider acceptance.
        try:
            row.status = "Uncertain - inspect Sent"
            row.updated_at = now()
            db.commit()
        except SQLAlchemyError:
            db.rollback()
        raise HTTPException(502, "Send outcome uncertain. Inspect the sender's Gmail Sent folder and email log before any further action.")
    try:
        row.status = "Sent"
        row.gmail_message_id = message_id
        row.updated_at = now()
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(500, "Gmail accepted the email, but log update failed. Inspect Sent; do not retry.")
    return {"email_id": email_id, "status": "Sent", "gmail_message_id": message_id, "recipient": p["recipient"]}
# PHASE10_INTEGRATION
# PHASE12_INTEGRATION
# PHASE18_INTEGRATION
