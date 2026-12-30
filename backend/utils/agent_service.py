"""PostgreSQL-backed local agent. Reuses Phase 4, 5 and 6 services."""
from backend.utils.company_policy_service import case_metadata
import os
from backend.utils import gemini_original_policy as original_ai
from backend.utils import automatic_gemini as automatic
from datetime import timedelta
from pathlib import Path
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from backend.models.agent import AgentControl, AgentEnrollment, AgentJob, now
from backend.models.db_models import VerificationCase
from backend.models.candidate_models import CandidateAccess, CandidateSubmission, CandidateDocument
from backend.models.document_review import DocumentReview
from backend.models.workflow_run import WorkflowRun
from backend.models.email_log import EmailLog
from backend.models.vendor_handoff import VendorHandoff
from backend.routes import workflow, email, vendor
from backend.utils.candidate_security import token_digest, missing_documents
from backend.utils.email_content import email_key
from backend.utils.gmail_service import test_recipient, sending_enabled, token_path
from backend.utils.agent_policy import plan, stable_key, managed_token, can_retry
from backend.utils import role_email_service as roles
from backend.models.role_email import RoleEmailRoute
from backend.utils import original_case_email_service as oe
from backend.utils import original_case_email_policy as original_mail

SECRET = Path(__file__).resolve().parents[2] / "secrets" / "agent_link.key"

def get_control(db):
    db.execute(insert(AgentControl).values(id=1, enabled=True).on_conflict_do_nothing(index_elements=["id"]))
    return db.get(AgentControl, 1)

def configured_recipient():
    try:
        return test_recipient()
    except ValueError:
        return None

def email_ready(enrollment,db=None):
    if db is not None and oe.registered(db,enrollment.case_id):
        return False  # Separate original-case mail authorization; never use legacy test mail.
    if db is not None and db.get(RoleEmailRoute,enrollment.case_id):
        return roles.role_ready(db,enrollment)
    return (enrollment.email_allowed and sending_enabled() and token_path().is_file()
            and enrollment.approved_recipient == configured_recipient()
            and bool(enrollment.approved_recipient))

def gemini_ready(enrollment):
    return (enrollment.gemini_allowed and os.getenv("AGENT_ALLOW_GEMINI", "false").lower().strip() == "true")

def link_for(db, enrollment):
    if not enrollment.link_nonce:
        return None
    access = db.get(CandidateAccess, enrollment.case_id)
    if not access or access.expires_at <= now():
        return None
    try:
        token = managed_token(SECRET.read_bytes(), enrollment.case_id, enrollment.link_nonce)
    except (OSError, ValueError):
        return None
    if token_digest(token) != access.token_hash:
        return None
    return "http://127.0.0.1:8502/?token=" + token

def latest_run(db, cid):
    return db.scalar(select(WorkflowRun).where(WorkflowRun.case_id == cid)
                     .order_by(WorkflowRun.created_at.desc(), WorkflowRun.run_id.desc()).limit(1))

def snapshot(db, enrollment):
    cid = enrollment.case_id
    from backend.utils.correction_guard import active_correction
    if active_correction(db,cid):
        return [], None
    case = db.get(VerificationCase, cid)
    if case is None or not case_metadata(db, case)["collection_ready"]:
        return [], None
    sub = db.get(CandidateSubmission, cid)
    submitted = bool(sub and sub.submitted_at)
    docs = db.execute(select(CandidateDocument.document_id, CandidateDocument.document_type)
                      .where(CandidateDocument.case_id == cid)).all()
    ids = sorted(d.document_id for d in docs)
    from backend.utils import original_vendor_service as ov
    from backend.models.closure import ClosureCase
    if oe.registered(db,cid):
        notices=oe.actions(db,case,enrollment)
        handoff=db.get(VendorHandoff,cid)
        closure=db.get(ClosureCase,cid)
        handed=bool((closure and closure.grant_id) or (handoff and handoff.stage in ("Handoff recorded","Response received")))
        # New original cases never fall through to local/test mail or synthetic analysis,
        # even before a form exists or after configuration changes.
        analysis=automatic.actions(cid,sub.form_data,sub.submitted_at,sub.updated_at,
            ids,enabled=enrollment.enabled,handed_off=handed) if sub else []
        return analysis + ov.actions(db,case,enrollment.enabled) + notices, None
    if sub and original_ai.has_automatic_notice(sub.form_data):
        # Original automatic jobs never enter test-mail or vendor pathways,
        # even when the organization disables or revokes cloud processing.
        handoff = db.get(VendorHandoff, cid)
        closure = db.get(ClosureCase,cid)
        handed = bool((closure and closure.grant_id) or (handoff and handoff.stage in ("Handoff recorded", "Response received")))
        return (automatic.actions(cid, sub.form_data, sub.submitted_at, sub.updated_at,
                                 ids, enabled=enrollment.enabled, handed_off=handed)
                + ov.actions(db,case,enrollment.enabled)), None
    missing = missing_documents(case.document_checklist, {d.document_type for d in docs})
    latest = latest_run(db, cid) if submitted else None
    reviews = db.execute(select(DocumentReview.document_id, DocumentReview.reviewed_at)
                         .where(DocumentReview.case_id == cid)).all() if submitted else []
    current = bool(latest and sub.updated_at <= latest.created_at and sorted(str(d.get("document_id")) for d in latest.report.get("documents", [])) == ids
                   and latest.report.get("analyzed_documents") == len(ids)
                   and {r.document_id for r in reviews} == set(ids)
                   and not any(r.reviewed_at > latest.created_at for r in reviews))
    handoff = db.get(VendorHandoff, cid)
    handed = bool(handoff and handoff.stage in ("Handoff recorded", "Response received"))
    vendor_current = bool(current and handoff and handoff.manifest.get("workflow_run_id") == latest.run_id)
    allowed = email_ready(enrollment,db)
    link = link_for(db, enrollment) if not submitted and allowed else None
    recipient = enrollment.approved_recipient
    invite_key = reminder_key = review_key = sent_at = last_reminder = None
    if link:
        access = db.get(CandidateAccess, cid)
        invite_key = email_key(cid, "invitation", recipient, access.token_hash)
        reminder_key = email_key(cid, "missing_reminder", recipient, missing=missing)
        old = db.scalar(select(EmailLog).where(EmailLog.dedupe_key == invite_key))
        if old and old.status == "Sent":
            sent_at = old.created_at
        last_reminder = db.scalar(select(EmailLog.created_at).where(EmailLog.case_id == cid,
            EmailLog.event == "missing_reminder", EmailLog.recipient == recipient, EmailLog.status == "Sent")
            .order_by(EmailLog.created_at.desc()).limit(1))
    if current and allowed:
        review_key = email_key(cid, "review_notice", roles.expected_recipient(db,enrollment,"review_notice"), review=latest.report)
    reminder_count = len(db.scalars(select(EmailLog.email_id).where(EmailLog.case_id == cid,
        EmailLog.event == "missing_reminder", EmailLog.status == "Sent")).all()) if link else 0
    state = {"reminder_count": reminder_count, "reminder_limit": 3 if enrollment.reminder_minutes == 1 else None,
             "enabled": enrollment.enabled, "handed_off": handed, "submitted": submitted,
             "current_run": latest.run_id if current else None,
             "workflow_context": [str(sub.submitted_at) if submitted else "", ids,
                                  latest.run_id if latest else None,
                                  sorted((r.document_id, str(r.reviewed_at)) for r in reviews)],
             "vendor_current": vendor_current, "email_allowed": allowed, "managed_link_valid": bool(link),
             "invitation_key": invite_key, "review_key": review_key, "reminder_key": reminder_key,
             "invitation_sent_at": sent_at, "last_reminder_at": last_reminder, "missing": missing,
             "reminder_minutes": enrollment.reminder_minutes, "now": now()}
    blocked = set(db.scalars(select(EmailLog.event).where(EmailLog.case_id == cid,
        EmailLog.status.in_(["Reserved", "Uncertain - inspect Sent"])))) if allowed else set()
    # Preserve visibility of uncertain existing records via the exact-key job, but
    # never send a new message of an uncertain event type.
    # The original-document pilot is for analysis only. Legacy fictional vendor
    # package/closure paths must not expose actual records.
    pilot=ov.is_original_case(db,cid)
    actions=[(a,c) for a,c in plan(state) if a not in blocked]
    if pilot and submitted:
        closure=db.get(ClosureCase,cid)
        actions=[] if closure and closure.grant_id else [(a,c) for a,c in actions if a=="workflow"]
        actions+=ov.actions(db,case,enrollment.enabled)
    return actions, link

def enqueue(db, cid, action, context):
    key = stable_key(cid, action, context)
    db.execute(insert(AgentJob).values(job_id=str(uuid4()), case_id=cid, action=action,
              dedupe_key=key, state="Pending", attempts=0, detail="", due_at=now(), created_at=now(), updated_at=now())
              .on_conflict_do_update(index_elements=["dedupe_key"],
                  set_={"state":"Pending","due_at":now(),"updated_at":now(),"detail":"Eligible again."},
                  where=AgentJob.state == "Skipped"))
    return key

def discover(db):
    enrolled = db.scalars(select(AgentEnrollment).where(AgentEnrollment.enabled.is_(True))).all()
    for e in enrolled:
        cid = e.case_id
        try:
            with db.begin_nested():
                actions, _ = snapshot(db, e)
                for action, context in actions:
                    enqueue(db, cid, action, context)
        except Exception:
            # A malformed legacy case must not stop discovery for all other cases.
            db.execute(insert(AgentJob).values(job_id=str(uuid4()),case_id=cid,action="discovery",
                dedupe_key=stable_key(cid,"discovery","error"),state="Needs review",attempts=0,
                detail="Case discovery failed; inspect local case and reports.",due_at=now(),created_at=now(),updated_at=now())
                .on_conflict_do_nothing(index_elements=["dedupe_key"]))
    db.commit()

def update_job(db, job_id, state, detail, retry=False):
    job = db.get(AgentJob, job_id)
    job.state, job.detail, job.updated_at = state, detail[:200], now()
    if retry:
        job.due_at = now() + timedelta(seconds=30)
    db.commit()

def execute(db, job):
    cid, action = job.case_id, job.action
    e = db.get(AgentEnrollment, cid)
    actions, link = snapshot(db, e)
    if job.dedupe_key not in {stable_key(cid, a, context) for a, context in actions}:
        return "Skipped", "No longer eligible; current case state will be checked again."
    if action in original_mail.EVENTS:
        return oe.send(db,job)
    if action == automatic.ACTION:
        sub = db.get(CandidateSubmission, cid)
        ids = list(db.scalars(select(CandidateDocument.document_id)
                    .where(CandidateDocument.case_id == cid)
                    .order_by(CandidateDocument.uploaded_at, CandidateDocument.document_id)))
        if not ids or not sub or not original_ai.automatic_approved(cid, sub.form_data):
            return "Skipped", "Automatic Gemini eligibility unavailable."
        for selected in automatic.batches(ids, original_ai.limit(cid, sub.form_data)):
            # Re-check current eligibility before each bounded batch. The
            # existing workflow also checks original authorization at dispatch.
            if not original_ai.automatic_approved(cid, sub.form_data):
                return "Needs review", "Automatic authorization changed; remaining documents not sent."
            result = workflow.run_case(cid, workflow.WorkflowRequest(
                original_pilot=True, analysis_engine="visual",
                visual_confirmed=True, gemini_document_ids=selected), db)
            if not automatic.batch_succeeded(result["report"], selected):
                return "Needs review", "One or more Gemini analyses unavailable. Inspect saved observations; no automatic retry."
        return "Succeeded", f"Direct Gemini reviewed {len(ids)} documents; human review required."
    if action == "workflow":
        sub=db.get(CandidateSubmission,cid)
        data=sub.form_data if sub else {}
        pilot=original_ai.original_case(cid,data)
        selected = []
        if gemini_ready(e) and (not pilot or original_ai.approved(cid,data)):
            reviewed = set(db.scalars(select(DocumentReview.document_id).where(DocumentReview.case_id == cid)))
            ids = db.scalars(select(CandidateDocument.document_id).where(CandidateDocument.case_id == cid)
                             .order_by(CandidateDocument.uploaded_at, CandidateDocument.document_id))
            selected = [i for i in ids if i not in reviewed][:original_ai.limit(cid,data)]
        result = workflow.run_case(cid, workflow.WorkflowRequest(synthetic_only=not pilot, original_pilot=pilot, gemini_document_ids=selected), db)
        return "Succeeded", f"Saved workflow {result['run_id']}; human review required."
    if action == "original_vendor_prepare":
        from backend.utils import original_vendor_service as ov
        context=next(c for a,c in actions if a==action)
        ov.prepare(db,cid,expected=context)
        return "Succeeded", "Original vendor package prepared locally; awaiting HR authorization."
    if action == "vendor_prepare":
        vendor.prepare(cid, vendor.Confirm(synthetic_only=True), db)
        return "Succeeded", "Vendor draft prepared; awaiting human approval."
    if action in ("invitation", "missing_reminder", "review_notice"):
        # Reuse Phase 5's existing recipient restrictions, reservation and duplicate protection.
        if not email_ready(e,db):
            return "Skipped", "Automated test email not authorized or disabled."
        req = email.EmailRequest(event=action, synthetic_only=True, candidate_link=link or "")
        p = email.prepare(db, cid, req)
        if p["recipient"] != roles.expected_recipient(db,e,action):
            return "Skipped", "Configured recipient changed; no send."
        existing = db.scalar(select(EmailLog).where(EmailLog.dedupe_key == p["dedupe_key"]))
        if existing:
            return ("Succeeded", "Existing accepted email reused; not resent.") if existing.status == "Sent" else (
                "Needs review", "Existing email reservation/uncertain outcome; inspect Gmail Sent.")
        # Enrollment grants one-time policy approval for test messages, not any other recipient.
        result = email.send(cid, email.SendRequest(**req.model_dump(), confirm_send=True,
                            preview_fingerprint=p["fingerprint"]), db)
        return "Succeeded", "Gmail accepted the test message; inspect inbox."
    return "Failed", "Unknown job type."

def tick(db):
    control = get_control(db)
    control.heartbeat = now()
    if not control.enabled:
        db.commit()
        return
    db.commit()
    discover(db)
    # One durable task per tick. No automatic external calls for non-enrolled cases.
    control = get_control(db)
    if not control.enabled:
        db.commit()
        return
    job = db.scalar(select(AgentJob).join(AgentEnrollment, AgentJob.case_id == AgentEnrollment.case_id)
                    .where(AgentJob.state == "Pending", AgentJob.due_at <= now(), AgentEnrollment.enabled.is_(True))
                    .order_by(AgentJob.created_at, AgentJob.job_id).limit(1).with_for_update(of=AgentJob))
    if job is None:
        db.commit()
        return
    job_id, action, cid = job.job_id, job.action, job.case_id
    job.state, job.updated_at = "Running", now()
    job.attempts += 1
    attempts = job.attempts
    # Record external intent before executing. A process crash never replays a running job.
    e = db.get(AgentEnrollment, cid)
    gemini_allowed = e.gemini_allowed
    db.commit()
    try:
        status, message = execute(db, job)
        update_job(db, job_id, status, message)
    except Exception as exc:
        db.rollback()
        # Do not store raw exception text: it may contain personal data, keys or links.
        code = f"HTTP {exc.status_code}" if isinstance(exc, HTTPException) else type(exc).__name__
        if can_retry(action, attempts, gemini_allowed):
            update_job(db, job_id, "Pending", f"{code}; local retry scheduled in 30 seconds.", retry=True)
        else:
            update_job(db, job_id, "Needs review", f"{code}; inspect the relevant dashboard/log. Not automatically retried.")
# PHASE11_INTEGRATION
# PHASE12_INTEGRATION
# PHASE17_INTEGRATION
# PHASE18_INTEGRATION
