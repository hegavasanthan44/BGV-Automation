"""Automatic original-case candidate/recruiter notices, reserved durably before Gmail."""
from datetime import timedelta
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select
from backend.models.original_case_email import OriginalCaseEmailRoute
from backend.models.agent import AgentEnrollment, AgentControl, AgentJob, now
from backend.models.candidate_models import CandidateAccess, CandidateSubmission, CandidateDocument
from backend.models.closure import ClosureCase
from backend.models.email_log import EmailLog
from backend.models.vendor_handoff import VendorHandoff, VendorReport
from backend.models.original_vendor import OriginalVendorGrant
from backend.utils import original_case_email_policy as policy
from backend.utils.agent_policy import stable_key
from backend.utils.candidate_security import missing_documents
from backend.utils.correction_guard import active_correction
from backend.utils.email_content import build_raw_email
from backend.utils.gmail_service import get_service, deliver, sending_enabled, token_path
from backend.utils.company_policy_service import case_metadata

def registered(db, cid):
    return db.get(OriginalCaseEmailRoute, cid)

def valid(db, case):
    return policy.enabled() and policy.matches(case, registered(db, case.case_id))

def ready(db, case, enrollment):
    return bool(enrollment and enrollment.enabled and valid(db, case)
                and sending_enabled() and token_path().is_file())

def queue_followup(db,case,source):
    """Called only after primary Gmail acceptance, in the same transaction.
    Existing historical primary logs never acquire a follow-up job automatically.
    """
    from backend.utils.agent_service import enqueue
    binding=registered(db,case.case_id)
    context=policy.followup_context(case,binding,source) if policy.enabled() else None
    if context is None:
        return None
    event,values=context
    return enqueue(db,case.case_id,event,values)

def planned_followups(db,case,binding,logs):
    """Only previously queued follow-up jobs may run, even after submission/closure."""
    proposals=[x for source in logs if (x:=policy.followup_context(case,binding,source)) is not None]
    if not proposals:
        return []
    keys=set(db.scalars(select(AgentJob.dedupe_key).where(
        AgentJob.case_id==case.case_id,AgentJob.action.in_(policy.FOLLOWUP_EVENTS),
        AgentJob.state.in_(["Pending","Running","Skipped"]))))
    return [(event,context) for event,context in proposals
            if stable_key(case.case_id,event,context) in keys]

def actions(db, case, enrollment, *, reservation=None):
    """A pending job is keyed by immutable contact binding and event context.
    Ignore only our own reservation when rechecking just before dispatch.
    """
    from backend.utils.agent_service import link_for
    from backend.utils import original_vendor_service as ov
    cid = case.case_id
    if not ready(db, case, enrollment) or active_correction(db, cid):
        return []
    control = db.get(AgentControl, 1)
    if not control or not control.enabled:
        return []
    binding = registered(db, cid)
    logs = list(db.scalars(select(EmailLog).where(EmailLog.case_id == cid,
                         EmailLog.event.in_(policy.EVENTS + ('signed_report_request',)))))
    blocked = {m.event for m in logs if m.status in ("Reserved","Uncertain - inspect Sent") and m.email_id != reservation}
    keys = {m.dedupe_key for m in logs if m.email_id != reservation}
    out = []
    def add(event, context):
        context = [binding.fingerprint, context]
        if event not in blocked and stable_key(cid,event,context) not in keys:
            out.append((event,context))
    sub = db.get(CandidateSubmission, cid)
    row = db.get(ClosureCase,cid)
    if row and row.revoked:
        return []
    for event,context in planned_followups(db,case,binding,logs):
        add(event,context[1])
    if not (sub and sub.submitted_at):
        if row and (row.closed_at or row.grant_id):
            return out
        link = link_for(db,enrollment)
        if not link:
            return out
        access = db.get(CandidateAccess,cid)
        # Do not send another invitation automatically after a link rotation.
        if not any(m.event == policy.INVITE and m.email_id != reservation for m in logs):
            add(policy.INVITE, access.token_hash)
        sent = [m for m in logs if m.event == policy.INVITE and m.status == "Sent"]
        reminders = [m for m in logs if m.event == policy.REMINDER and m.status == "Sent"]
        if sent and len(reminders) < 3:
            received = set(db.scalars(select(CandidateDocument.document_type).where(CandidateDocument.case_id==cid)))
            missing = missing_documents(case.document_checklist, received)
            if missing and now() >= max(m.created_at for m in sent+reminders) + timedelta(minutes=enrollment.reminder_minutes):
                add(policy.REMINDER, [access.token_hash,sorted(missing)])
        return out
    # Only a current, successful report can trigger a review notice.
    if not (row and row.grant_id):
        try:
            ov.current_manifest(db,case)
        except HTTPException:
            return out
        add(policy.REVIEW, "initial-review")
        return out
    grant=db.get(OriginalVendorGrant,cid)
    h=db.get(VendorHandoff,cid)
    if not grant or not h:
        return out
    try:
        ov.bound_grant(db,case,row)
        ov.fresh(db,case,h,row.fingerprint)
    except HTTPException:
        return out
    from backend.utils import closure_service as cl
    if cl.accepted(db,row,cl.INVITE):
        add(policy.HANDOFF, grant.grant_id)
    report_exists = bool(row.signed_report_id and db.scalar(select(VendorReport.report_id).where(
        VendorReport.report_id==row.signed_report_id,VendorReport.case_id==cid)))
    if cl.accepted(db,row,cl.SIGNED) and report_exists:
        add(policy.REPORT, row.signed_report_id)
        if row.closed_at and row.closed_by and case.overall_status=="Completed":
            add(policy.CLOSED,row.signed_report_id)
    return out

def render_message(db,case,event,link):
    """Read the same saved checklist/policy as the candidate portal, not a generic list."""
    metadata=case_metadata(db,case)
    if not metadata.get("collection_ready"):
        raise HTTPException(409,"Company case policy unavailable.")
    expiry=None
    pending=None
    if event in (policy.INVITE,policy.REMINDER):
        access=db.get(CandidateAccess,case.case_id)
        if not access:
            raise HTTPException(409,"Current candidate access unavailable.")
        expiry=access.expires_at
        if event==policy.REMINDER:
            received=set(db.scalars(select(CandidateDocument.document_type).where(
                CandidateDocument.case_id==case.case_id)))
            pending=missing_documents(case.document_checklist,received)
    return policy.message(case,event,link,metadata=metadata,missing=pending,expiry=expiry)

def send(db, job):
    from backend.utils.closure_service import lock_case
    from backend.utils.agent_service import link_for
    cid, event, key = job.case_id, job.action, job.dedupe_key
    if event not in policy.EVENTS:
        return "Skipped", "Unknown original-case notification."
    case = lock_case(db,cid)
    enrollment = db.get(AgentEnrollment,cid)
    def eligible(case, enrollment, reservation=None):
        return key in {stable_key(cid,a,c) for a,c in actions(db,case,enrollment,reservation=reservation) if a==event}
    if not eligible(case,enrollment):
        db.rollback()
        return "Skipped", "Original-case contact or event authorization unavailable."
    link = link_for(db,enrollment) if event in (policy.INVITE,policy.REMINDER) else None
    target, subject, body = render_message(db,case,event,link)
    service = get_service()
    raw = build_raw_email(target,subject,body)
    eid = str(uuid4())
    db.add(EmailLog(email_id=eid,case_id=cid,event=event,recipient=target,subject=subject,
                    dedupe_key=key,status="Reserved"))
    db.commit()
    # Durable intent remains even if the process stops after the provider call.
    case = lock_case(db,cid)
    enrollment = db.get(AgentEnrollment,cid)
    mail = db.get(EmailLog,eid)
    if not eligible(case,enrollment,eid):
        mail.status="Cancelled";mail.updated_at=now();db.commit()
        return "Needs review","Authorization or case state changed before send; no email sent."
    link = link_for(db,enrollment) if event in (policy.INVITE,policy.REMINDER) else None
    if render_message(db,case,event,link)!=(target,subject,body):
        mail.status="Cancelled";mail.updated_at=now();db.commit()
        return "Needs review","Contact or link changed; no email sent."
    try:
        mid=deliver(service,raw)
    except Exception:
        mail.status="Uncertain - inspect Sent";mail.updated_at=now();db.commit()
        return "Needs review","Gmail outcome uncertain. Inspect Sent; no automatic replay."
    mail.status="Sent";mail.gmail_message_id=mid;mail.updated_at=now()
    if event in policy.FOLLOWUP_BY_SOURCE:
        queue_followup(db,case,mail)
    db.commit()
    return "Succeeded","Gmail accepted the registered-address message; delivery not verified."
