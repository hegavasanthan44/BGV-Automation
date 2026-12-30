"""Case-scoped vendor authorization and durable, at-most-once automatic test email."""
from backend.utils.company_policy_service import require_collection_ready, case_metadata
from datetime import timedelta
from pathlib import Path
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select
from backend.models.closure import ClosureCase
from backend.models.agent import AgentControl, AgentEnrollment, AgentJob
from backend.models.db_models import VerificationCase
from backend.models.vendor_handoff import VendorHandoff, now
from backend.models.email_log import EmailLog
from backend.models.workflow_run import WorkflowRun
from backend.routes import vendor
from backend.utils.closure_cc import configured_inboxes, record_cc
from backend.utils import role_email_service as roles
from backend.utils.closure_policy import vendor_token, digest_token, make_items, all_passed
from backend.utils.agent_policy import stable_key
from backend.utils.email_content import build_raw_email
from backend.utils.gmail_service import sending_enabled, token_path, get_service, deliver

SECRET=Path(__file__).resolve().parents[2]/"secrets"/"agent_link.key"
INVITE="vendor_invitation"
SIGNED="signed_report_request"

def lock_case(db,cid):
    case=db.scalar(select(VerificationCase).where(VerificationCase.case_id==cid).with_for_update())
    if not case:
        raise HTTPException(404,"Case not found.")
    require_collection_ready(db, case)
    return case

def row_for(db,cid):
    row=db.get(ClosureCase,cid)
    if not row:
        raise HTTPException(409,"Enable Phase 10 for this fictional case first.")
    return row

def freeze_guard(db,cid):
    from backend.utils.correction_guard import active_correction
    if active_correction(db,cid):
        raise HTTPException(409,"Phase 11 correction is pending; review and package changes are paused.")
    row=db.get(ClosureCase,cid)
    if row and row.grant_id:
        raise HTTPException(409,"Phase 10 owns this approved snapshot. Use Vendor Closure; earlier review/handoff mutations are locked.")

def fresh(db,case,row):
    handoff=vendor.get_row(db,case.case_id)
    vendor.fresh(db,case,handoff,row.fingerprint)
    return handoff

def token_for(row):
    try:
        token=vendor_token(SECRET.read_bytes(),row.case_id,row.grant_id)
    except (OSError,ValueError):
        raise HTTPException(409,"Agent link secret unavailable.")
    if digest_token(token)!=row.token_hash:
        raise HTTPException(409,"Vendor link secret changed; revoke this test grant.")
    return token

def email_key(row,event):
    return stable_key(row.case_id,event,row.grant_id)

def mail_row(db,row,event):
    if not row.grant_id:
        return None
    return db.scalar(select(EmailLog).where(EmailLog.dedupe_key==email_key(row,event)))

def accepted(db,row,event):
    m=mail_row(db,row,event)
    return bool(m and m.status=="Sent")

def access(db,token,code=''):
    digest=digest_token(token)
    if not digest:
        raise HTTPException(401,"Private vendor link required.")
    cid=db.scalar(select(ClosureCase.case_id).where(ClosureCase.token_hash==digest))
    if not cid:
        raise HTTPException(401,"Vendor link invalid.")
    case=lock_case(db,cid)
    row=row_for(db,cid)
    if row.token_hash!=digest or row.revoked or row.closed_at or not row.expires_at or row.expires_at<=now():
        raise HTTPException(401,"Vendor link expired, revoked or closed.")
    if not accepted(db,row,INVITE):
        raise HTTPException(409,"Vendor invitation has not been recorded as accepted.")
    from backend.utils import original_vendor_service as ov
    from backend.utils import original_vendor_policy as op
    if ov.is_original_case(db,cid):
        grant=ov.bound_grant(db,case,row)
        if not op.code_matches(code,grant.code_hash):
            raise HTTPException(401,"Separate vendor access code required.")
        handoff=ov.fresh(db,case,db.get(VendorHandoff,cid),row.fingerprint)
    else:
        handoff=fresh(db,case,row)
    return case,row,handoff

def new_grant(db,case,row,expected):
    if row.grant_id or row.revoked:
        raise HTTPException(409,"This case already has a grant or was revoked. Use a new fictional case.")
    handoff=vendor.get_row(db,case.case_id)
    vendor.fresh(db,case,handoff,expected)
    if handoff.stage not in ("Prepared","Approved"):
        raise HTTPException(409,"Use a newly prepared case without a recorded manual handoff.")
    enrollment=db.get(AgentEnrollment,case.case_id)
    if not enrollment or not enrollment.enabled or not enrollment.email_allowed:
        raise HTTPException(409,"Enroll this case with automatic test emails first.")
    try:
        if not roles.enrollment_matches(db,enrollment,row) or roles.vendor_inboxes(db,row.case_id)!=(row.test_to,row.test_cc) or not sending_enabled() or not token_path().is_file():
            raise ValueError("Check the approved inboxes, Gmail enable flag and OAuth token.")
        grant=str(uuid4())
        token=vendor_token(SECRET.read_bytes(),case.case_id,grant)
        run=db.get(WorkflowRun,handoff.manifest["workflow_run_id"])
        items=make_items(handoff.manifest,run.report)
    except (ValueError,OSError) as exc:
        raise HTTPException(409,str(exc))
    row.grant_id=grant
    row.token_hash=digest_token(token)
    row.fingerprint=handoff.fingerprint
    row.expires_at=now()+timedelta(days=7)
    row.items=items
    row.updated_at=now()
    handoff.stage="Approved"
    vendor.event(db,handoff,"Phase 10 test sharing approved",{"fingerprint":row.fingerprint})
    db.commit()

def next_event(db,row):
    if not row.grant_id or row.revoked or row.closed_at or row.expires_at<=now():
        return None
    invite=mail_row(db,row,INVITE)
    if not invite:
        return INVITE
    if invite.status=="Sent" and all_passed(row.items) and not row.signed_report_id and not mail_row(db,row,SIGNED):
        return SIGNED
    return None

def eligible(db,row):
    from backend.utils.original_vendor_service import is_original_case
    if is_original_case(db,row.case_id):return False
    control=db.get(AgentControl,1)
    enrollment=db.get(AgentEnrollment,row.case_id)
    try:
        return bool(control and control.enabled and enrollment and enrollment.enabled and enrollment.email_allowed
            and roles.enrollment_matches(db,enrollment,row) and sending_enabled() and token_path().is_file()
            and roles.vendor_inboxes(db,row.case_id)==(row.test_to,row.test_cc))
    except ValueError:
        return False

def message(row,event):
    link="http://127.0.0.1:8504/?token="+token_for(row)
    from backend.utils.professional_email import professional_enabled,vendor_message
    if professional_enabled():
        return vendor_message(row.case_id,event,link,row.expires_at)
    if event==INVITE:
        subject="[BGV TEST] Background Verification — Vendor Verification Request"
        body="Please inspect the approved test documents and record vendor verification results and comments."
    else:
        subject="[BGV TEST] Request for Signed BGV Report"
        body="All checklist items have a recorded test vendor Passed entry. Please upload the signed test BGV report."
    return subject, ("Fictional local test only; no actual candidate or vendor action requested.\n\n"
                     +"Case: "+row.case_id+"\n"+body+"\n\nPrivate localhost portal: "+link+
                     "\nKeep this link private. No official verification or hiring decision.")

def send_one(db,cid):
    case=lock_case(db,cid)
    row=row_for(db,cid)
    from backend.models.original_vendor import OriginalVendorGrant
    from backend.utils import original_vendor_service as ov, original_vendor_policy as op
    original=bool(db.get(OriginalVendorGrant,cid))
    eligible_for_send=ov.ready if original else eligible
    def current(case,row):
        return ov.fresh(db,case,db.get(VendorHandoff,cid),row.fingerprint) if original else fresh(db,case,row)
    action=next_event(db,row)
    if not action or not eligible_for_send(db,row):
        db.rollback();return
    handoff=current(case,row)
    if (action==INVITE and handoff.stage!="Approved") or (action==SIGNED and handoff.stage!="Handoff recorded"):
        db.rollback();return
    if db.get(roles.RoleEmailRoute,cid) and db.scalar(select(EmailLog.email_id).where(
            EmailLog.case_id==cid,EmailLog.event==action,EmailLog.status.in_(["Reserved","Uncertain - inspect Sent"])).limit(1)):
        db.rollback();return
    # Prepare MIME and OAuth before persisting external intent. No send has occurred.
    if original:
        target=ov.bound_grant(db,case,row).recipient
        cc=None
        subject,body=op.message(action,token_for(row),case=case,metadata=case_metadata(db,case),
                                manifest=handoff.manifest,expiry=row.expires_at)
    else:
        target,cc=row.test_to,row.test_cc
        subject,body=message(row,action)
    service=get_service()
    raw=build_raw_email(target,subject,body,cc=cc)
    key=email_key(row,action)
    eid,jid=str(uuid4()),str(uuid4())
    db.add(EmailLog(email_id=eid,case_id=cid,event=action,recipient=target,
               subject=subject,dedupe_key=key,status="Reserved"))
    db.flush()
    if cc:record_cc(db,eid,cc)
    db.add(AgentJob(job_id=jid,case_id=cid,action=action,dedupe_key=key,state="Running",
                    attempts=1,detail="Vendor email reserved; no automatic replay."))
    db.commit()
    # Reacquire case lock and recheck grant/inventory/authorization after reservation.
    # Hold this lock during the provider call (case mutations wait).
    try:
        case=lock_case(db,cid)
        row=row_for(db,cid)
        handoff=current(case,row)
        valid=(eligible_for_send(db,row) and not row.revoked and not row.closed_at and row.expires_at>now()
               and email_key(row,action)==key and
               ((action==INVITE and handoff.stage=="Approved") or
                (action==SIGNED and handoff.stage=="Handoff recorded" and all_passed(row.items)
                    and not row.signed_report_id and accepted(db,row,INVITE))))
        if valid and original:
            valid=(ov.bound_grant(db,case,row).recipient==target and
                   op.message(action,token_for(row),case=case,metadata=case_metadata(db,case),
                              manifest=handoff.manifest,expiry=row.expires_at)==(subject,body))
        if not valid:
            email=db.get(EmailLog,eid); job=db.get(AgentJob,jid)
            email.status="Cancelled";email.updated_at=now()
            job.state="Needs review";job.detail="Authorization changed before send; no send attempted.";job.updated_at=now()
            db.commit();return
    except Exception:
        db.rollback()
        # Reservation remains; never replay.
        raise
    email=db.get(EmailLog,eid); job=db.get(AgentJob,jid)
    try:
        mid=deliver(service,raw)
    except Exception:
        email.status="Uncertain - inspect Sent";email.updated_at=now()
        job.state="Needs review";job.detail="Gmail outcome uncertain. Inspect Sent; never retry blindly.";job.updated_at=now()
        db.commit();return
    email.status="Sent";email.gmail_message_id=mid;email.updated_at=now()
    job.state="Succeeded";job.detail=("Gmail accepted authorized vendor email; delivery not verified." if original else "Gmail accepted test email; delivery not verified.");job.updated_at=now()
    if action==INVITE:
        handoff.stage="Handoff recorded"
        handoff.checks=[{**c,"state":"Requested"} for c in handoff.checks]
        case.vendor_status="In Progress"
        case.overall_status="Vendor Verification"
        vendor.event(db,handoff,"Original vendor invitation accepted" if original else "Phase 10 test handoff accepted",{"email_id":eid})
    else:
        vendor.event(db,handoff,"Original signed report requested" if original else "Signed test report requested",{"email_id":eid})
        if original:
            from backend.utils.original_case_email_service import queue_followup
            queue_followup(db,case,email)
    row.updated_at=now()
    db.commit()

def closure_tick(db):
    """Use the existing single worker/advisory lock; at most one new external send per tick."""
    control=db.get(AgentControl,1)
    if not control or not control.enabled:
        db.rollback();return
    cids=list(db.scalars(select(ClosureCase.case_id).where(ClosureCase.grant_id.is_not(None),
        ClosureCase.revoked.is_(False),ClosureCase.closed_at.is_(None))))
    db.rollback()
    for cid in cids:
        try:
            row=row_for(db,cid)
            from backend.models.original_vendor import OriginalVendorGrant
            from backend.utils.original_vendor_service import ready
            pending=next_event(db,row) and (ready(db,row) if db.get(OriginalVendorGrant,cid) else eligible(db,row))
            db.rollback()
            if pending:
                send_one(db,cid)
                return
        except Exception as exc:
            db.rollback()
            print("Phase 10 vendor task blocked:",type(exc).__name__,"(inspect local Vendor Closure status)")
# PHASE11_INTEGRATION
# PHASE12_INTEGRATION
# PHASE17_INTEGRATION
# PHASE18_INTEGRATION
# PHASE19_INTEGRATION
