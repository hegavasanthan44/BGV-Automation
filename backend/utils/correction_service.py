"""Controlled revision of a submitted fictional document. Same case; new inventory and approval."""
from backend.utils.discrepancy_policy import review_digest,document_discrepancy,summarize_review,VERSION
import hashlib
from datetime import timedelta
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select
from backend.models.correction import DocumentCorrection
from backend.models.candidate_models import CandidateDocument,CandidateSubmission
from backend.models.closure import ClosureCase
from backend.models.document_review import DocumentReview
from backend.models.email_log import EmailLog
from backend.models.agent import AgentJob,AgentControl
from backend.models.vendor_handoff import VendorHandoff,now
from backend.routes import vendor
from backend.utils import closure_service as cl
from backend.utils.correction_guard import active_correction
from backend.utils.correction_policy import correction_token,digest_token,replacement_allowed,may_request
from backend.utils.closure_cc import record_cc
from backend.utils import role_email_service as roles
from backend.utils.agent_policy import stable_key
from backend.utils.email_content import build_raw_email
from backend.utils.gmail_service import get_service,deliver
from backend.utils.candidate_security import validate_upload

EVENT="document_correction"

def mail_key(r):
    return stable_key(r.case_id,EVENT,r.request_id)

def mail_row(db,r):
    return db.scalar(select(EmailLog).where(EmailLog.dedupe_key==mail_key(r)))

def token_for(r):
    try:t=correction_token(cl.SECRET.read_bytes(),r.case_id,r.request_id)
    except (OSError,ValueError):raise HTTPException(409,"Agent secret unavailable.")
    if digest_token(t)!=r.token_hash:raise HTTPException(409,"Agent key changed; correction link cannot be recovered.")
    return t

def current_eligible(db,r,row):
    return bool(r.state=="Requested" and r.expires_at>now() and row and row.revoked
                and row.grant_id==r.prior_snapshot.get("grant_id")
                and not row.closed_at and not row.signed_report_id and cl.eligible(db,row))

def request_correction(db,cid,document_id,expected,reason,actor,review_digest_expected=None):
    case=cl.lock_case(db,cid)
    row=cl.row_for(db,cid)
    h=vendor.get_row(db,cid)
    reason=reason.strip()
    if not reason or len(reason)>500:
        raise HTTPException(400,"Enter the specific fictional correction reason.")
    if not may_request(row.closed_at,row.signed_report_id,cl.mail_row(db,row,cl.SIGNED),
                       active_correction(db,cid),row.revoked):
        raise HTTPException(409,"Correction unavailable for closed, signed-requested, revoked or already correcting case.")
    if not cl.eligible(db,row):
        raise HTTPException(409,"Enable the enrolled agent, matching owned test inboxes and Gmail first.")
    if not row.grant_id and h.stage not in ("Prepared","Approved"):
        raise HTTPException(409,"Only Phase 10 managed cases without legacy recorded handoff are supported.")
    if row.grant_id and (h.stage not in ("Approved","Handoff recorded") or row.fingerprint!=expected):
        raise HTTPException(409,"Current Phase 10 grant is not eligible.")
    vendor.fresh(db,case,h,expected)
    sub=db.get(CandidateSubmission,cid)
    if not sub or not sub.submitted_at:
        raise HTTPException(409,"Candidate must submit before correction.")
    d=db.scalar(select(CandidateDocument).where(CandidateDocument.document_id==document_id,CandidateDocument.case_id==cid))
    if not d or document_id not in {x["document_id"] for x in h.manifest["documents"]}:
        raise HTTPException(404,"Document not in the current reviewed package.")
    if hashlib.sha256(bytes(d.content)).hexdigest()!=d.sha256:
        raise HTTPException(409,"Original bytes do not match recorded digest.")
    rev=db.get(DocumentReview,document_id)
    reviewed=rev.result if rev else None
    if review_digest_expected is not None and review_digest(reviewed)!=review_digest_expected:
        raise HTTPException(409,"Review changed; refresh and explicitly authorize the current observation.")
    draft=document_discrepancy(reviewed,d.document_type)
    rid=str(uuid4())
    try:token=correction_token(cl.SECRET.read_bytes(),cid,rid)
    except (OSError,ValueError):raise HTTPException(409,"Agent secret unavailable.")
    prior={"grant_id":row.grant_id,"fingerprint":h.fingerprint,"stage":h.stage,"manifest":h.manifest,
           "items":row.items,"vendor_checks":h.checks,"vendor_reference":h.vendor_reference,
           "case_verification_checklist":case.verification_checklist,"prior_overall_status":case.overall_status,
           "old_extension":d.extension,"old_uploaded_at":d.uploaded_at.isoformat(),
           "reviewed_at":rev.reviewed_at.isoformat() if rev else None}
    prior["phase16"]={"version":VERSION,"before":summarize_review(reviewed,d.document_type),
                      "draft":draft["draft"],"draft_kind":draft["kind"],
                      "reason_matches_draft":reason==draft["draft"],"review_digest":draft["review_digest"]}
    request=DocumentCorrection(request_id=rid,case_id=cid,state="Requested",reason=reason,
        document_id=d.document_id,document_type=d.document_type,original_filename=d.filename,
        original_sha256=d.sha256,original_content=bytes(d.content),original_review=rev.result if rev else None,
        prior_snapshot=prior,requested_by=actor[:64],token_hash=digest_token(token),
        expires_at=now()+timedelta(days=7))
    db.add(request)
    # Immediate revocation. Keep old grant and evidence until replacement is committed.
    row.revoked=True
    row.updated_at=now()
    case.overall_status="Correction requested"
    vendor.event(db,h,"Phase 11 correction requested",{"request_id":rid,"document_id":d.document_id})
    db.commit()
    return rid

def authenticate(db,token):
    digest=digest_token(token)
    if not digest:raise HTTPException(401,"Private correction link required.")
    found=db.execute(select(DocumentCorrection.request_id,DocumentCorrection.case_id).where(
        DocumentCorrection.token_hash==digest)).first()
    if not found:raise HTTPException(401,"Correction link invalid.")
    case=cl.lock_case(db,found.case_id)
    r=db.get(DocumentCorrection,found.request_id,populate_existing=True)
    row=cl.row_for(db,case.case_id)
    if (not r or r.token_hash!=digest or r.state!="Requested" or r.expires_at<=now()
            or not row.revoked or row.closed_at or row.signed_report_id):
        raise HTTPException(401,"Correction link expired, completed or revoked.")
    m=mail_row(db,r)
    if not m or m.status!="Sent":
        raise HTTPException(409,"Correction invitation is not recorded as accepted.")
    return case,row,r

def replace_document(db,case,row,r,filename,data):
    if r.prior_snapshot.get("phase17"):
        raise HTTPException(400,"This link requires a form field revision.")
    h=vendor.get_row(db,case.case_id)
    if h.fingerprint!=r.prior_snapshot["fingerprint"] or row.grant_id!=r.prior_snapshot["grant_id"]:
        raise HTTPException(409,"Approved snapshot changed; inspect case.")
    if row.closed_at or row.signed_report_id or cl.mail_row(db,row,cl.SIGNED):
        raise HTTPException(409,"Signed report stage has been reached; correction blocked.")
    old=db.scalar(select(CandidateDocument).where(CandidateDocument.case_id==case.case_id,
                  CandidateDocument.document_id==r.document_id))
    if not old or old.sha256!=r.original_sha256 or hashlib.sha256(bytes(old.content)).hexdigest()!=r.original_sha256:
        raise HTTPException(409,"Original document changed; inspect case.")
    try:name,extension=validate_upload(filename,data)
    except ValueError as exc:raise HTTPException(400,str(exc))
    sha=hashlib.sha256(data).hexdigest()
    hashes=db.scalars(select(CandidateDocument.sha256).where(CandidateDocument.case_id==case.case_id))
    if not replacement_allowed(r.original_sha256,sha,hashes):
        raise HTTPException(409,"Use a different fictional document not already uploaded in this case.")
    from backend.utils.upload_check_service import check_upload
    new_id=str(uuid4())
    check_upload(db,case,r.document_type,name,extension,data,new_id)
    # Preserve the original in correction history; remove only its *current* review and current inventory row.
    rev=db.get(DocumentReview,old.document_id)
    if rev:db.delete(rev);db.flush()
    db.delete(old);db.flush()
    db.add(CandidateDocument(document_id=new_id,case_id=case.case_id,document_type=r.document_type,
        filename=name,extension=extension,size_bytes=len(data),sha256=sha,content=data))
    sub=db.get(CandidateSubmission,case.case_id)
    sub.updated_at=now() # original finalized timestamp stays intact; no unrestricted candidate edits
    r.state="Replaced";r.replaced_at=now();r.replacement_document_id=new_id
    r.replacement_filename=name;r.replacement_sha256=sha
    # Supersede (never reactivate) old grant. Agent will build a new report+manifest using new doc ID.
    row.grant_id=None;row.token_hash=None;row.fingerprint=None;row.expires_at=None
    row.revoked=False;row.items=[];row.updated_at=now()
    h.stage="Prepared";h.vendor_reference=None
    h.checks=[{"check_name":name,"state":"Pending","note":""} for name in h.manifest["checks"]]
    case.verification_checklist=[{**x,"vendor_status":"Pending","vendor_comments":None} for x in case.verification_checklist]
    case.vendor_status="Not Started";case.document_status="Received";case.signed_report_status="Pending";case.overall_status="Awaiting AI Review"
    vendor.event(db,h,"Phase 11 replacement received",{"request_id":r.request_id,"old_document_id":r.document_id,"new_document_id":new_id})
    db.commit()
    return new_id

def send_one(db,rid,cid):
    case=cl.lock_case(db,cid)
    row=db.get(ClosureCase,cid)
    r=db.get(DocumentCorrection,rid,populate_existing=True)
    if not r or not current_eligible(db,r,row) or mail_row(db,r):
        db.rollback();return False
    token=token_for(r)
    form_revision=bool(r.prior_snapshot.get("phase17"))
    subject="[BGV TEST] Background Verification — Form Correction Required" if form_revision else "[BGV TEST] Background Verification — Document Correction Required"
    # Reason stays in the case-scoped portal; no private document contents or candidate details in email.
    body=("Fictional local test only. No real candidate action requested.\n"
          +"Case: "+cid+("\nPlease inspect and revise the authorized test form field.\n" if form_revision else "\nPlease review the correction request and upload the requested test replacement document.\n")
          +"Private localhost portal: http://127.0.0.1:8505/?token="+token+"\nKeep this link private.")
    service=get_service()
    to,cc=roles.correction_inboxes(db,row)
    from backend.utils.professional_email import professional_enabled,correction_message
    if professional_enabled():
        name=case.candidate_name if db.get(roles.RoleEmailRoute,cid) and to.casefold()==case.candidate_email.casefold() else None
        subject,body=correction_message(cid,form_revision,"http://127.0.0.1:8505/?token="+token,r.expires_at,name)
    if db.get(roles.RoleEmailRoute,cid) and db.scalar(select(EmailLog.email_id).where(EmailLog.case_id==cid,EmailLog.event==EVENT,EmailLog.status.in_(["Reserved","Uncertain - inspect Sent"])).limit(1)):
        db.rollback();return False
    raw=build_raw_email(to,subject,body,cc=cc)
    key=mail_key(r)
    eid,jid=str(uuid4()),str(uuid4())
    db.add(EmailLog(email_id=eid,case_id=cid,event=EVENT,recipient=to,subject=subject,dedupe_key=key,status="Reserved"))
    db.flush();record_cc(db,eid,cc)
    db.add(AgentJob(job_id=jid,case_id=cid,action=EVENT,dedupe_key=key,state="Running",attempts=1,
                    detail="Correction email reserved; no automatic replay."))
    db.commit()
    # Recheck after durable reservation. The case lock serializes replacement/revocation with send.
    case=cl.lock_case(db,cid)
    row=db.get(ClosureCase,cid)
    r=db.get(DocumentCorrection,rid,populate_existing=True)
    m=db.get(EmailLog,eid);j=db.get(AgentJob,jid)
    if not r or not current_eligible(db,r,row) or mail_key(r)!=key or roles.correction_inboxes(db,row)!=(to,cc):
        m.status="Cancelled";m.updated_at=now();j.state="Needs review";j.detail="Authorization changed; no send attempted.";j.updated_at=now();db.commit();return True
    try:mid=deliver(service,raw)
    except Exception:
        m.status="Uncertain - inspect Sent";m.updated_at=now()
        j.state="Needs review";j.detail="Gmail outcome uncertain; inspect Sent, never blindly retry.";j.updated_at=now()
        db.commit();return True
    m.status="Sent";m.gmail_message_id=mid;m.updated_at=now()
    j.state="Succeeded";j.detail="Gmail accepted correction test email; delivery not verified.";j.updated_at=now()
    vendor.event(db,vendor.get_row(db,cid),"Phase 11 correction email accepted",{"request_id":rid,"email_id":eid})
    db.commit();return True

def correction_tick(db):
    control=db.get(AgentControl,1)
    if not control or not control.enabled:db.rollback();return
    pending=list(db.execute(select(DocumentCorrection.request_id,DocumentCorrection.case_id).where(
        DocumentCorrection.state=="Requested",DocumentCorrection.expires_at>now()).order_by(DocumentCorrection.created_at)))
    db.rollback()
    for rid,cid in pending:
        try:
            if send_one(db,rid,cid):return
        except Exception as exc:
            db.rollback()
            print("Phase 11 correction task blocked:",type(exc).__name__,"(inspect Document Corrections)")
# PHASE16_INTEGRATION
# PHASE17_INTEGRATION
# PHASE18_INTEGRATION
# PHASE19_INTEGRATION
