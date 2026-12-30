"""Prepare exact current packages locally and authorize one recipient/grant per original case."""
from datetime import timedelta
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select
from backend.models.original_vendor import OriginalVendorGrant
from backend.models.original_case_email import OriginalCaseEmailRoute
from backend.models.closure import ClosureCase
from backend.models.db_models import VerificationCase
from backend.models.candidate_models import CandidateSubmission, CandidateDocument
from backend.models.document_review import DocumentReview
from backend.models.hr_comparison import HRComparisonReview as HR
from backend.utils import hr_comparison_policy as hr
from backend.models.workflow_run import WorkflowRun
from backend.models.vendor_handoff import VendorHandoff, now
from backend.models.agent import AgentControl, AgentEnrollment
from backend.models.email_log import EmailLog
from backend.routes import vendor
from backend.utils import original_vendor_policy as policy, gemini_original_policy as original_ai
from backend.utils.vendor_handoff import build_manifest, fingerprint
from backend.utils.closure_policy import vendor_token, digest_token, make_items
from backend.utils.correction_guard import active_correction
from backend.utils.gmail_service import sending_enabled, token_path

def is_original_case(db, cid):
    sub = db.get(CandidateSubmission, cid)
    h = db.get(VendorHandoff, cid)
    return bool(db.get(OriginalCaseEmailRoute, cid) or db.get(OriginalVendorGrant, cid) or
                (h and h.manifest.get("sharing_mode") == policy.MODE) or
                original_ai.original_case(cid, sub.form_data if sub else {}))

def require_original(db, cid):
    if not is_original_case(db, cid):
        raise HTTPException(409, "This case is not authorized for original-document processing.")

def deny_original(db, cid):
    if is_original_case(db, cid):
        raise HTTPException(409, "Use the separate authorized original-document vendor workflow.")

def current_manifest(db, case):
    require_original(db, case.case_id)
    if active_correction(db, case.case_id):
        raise HTTPException(409, "Resolve the pending correction first.")
    vendor.require_collection_ready(db, case)
    sub = db.get(CandidateSubmission, case.case_id)
    if not sub or not sub.submitted_at:
        raise HTTPException(409, "Final candidate submission is required.")
    run = db.scalar(select(WorkflowRun).where(WorkflowRun.case_id == case.case_id)
                    .order_by(WorkflowRun.created_at.desc(), WorkflowRun.run_id.desc()).limit(1))
    if not run or sub.updated_at > run.created_at:
        raise HTTPException(409, "Run a fresh document workflow for the current submission.")
    cols = (CandidateDocument.document_id, CandidateDocument.document_type, CandidateDocument.filename,
            CandidateDocument.size_bytes, CandidateDocument.sha256)
    docs = [dict(x) for x in db.execute(select(*cols).where(CandidateDocument.case_id == case.case_id)).mappings()]
    reviews = list(db.scalars(select(DocumentReview).where(DocumentReview.case_id == case.case_id)))
    if any(r.reviewed_at > run.created_at for r in reviews):
        raise HTTPException(409, "Saved reviews changed; refresh the workflow report before sharing.")
    if not set(case.document_checklist.get("mandatory", [])) <= {d["document_type"] for d in docs}:
        raise HTTPException(409, "Missing mandatory document categories.")
    try:
        policy.verify_reviews(docs, run.report, {r.document_id:r.result for r in reviews})
    except ValueError as exc:
        raise HTTPException(409, str(exc).replace("Test package","Vendor package")) from None
    # Freeze the latest current HR field interpretations too. Historical notes
    # are retained privately and are not included in the vendor archive.
    by_doc={d["document_id"]:d for d in docs}
    keys={r.document_id:hr.evidence_key(case.case_id,r.document_id,by_doc[r.document_id]["sha256"],
          sub.form_data,r.result,r.reviewed_at) for r in reviews}
    choices={r.document_id:{x["field"] for x in hr.supported_fields(r.result,sub.form_data)} for r in reviews}
    annotations={}
    for e in db.scalars(select(HR).where(HR.case_id==case.case_id).order_by(HR.created_at.desc(),HR.event_id.desc())):
        if e.evidence_key==keys.get(e.document_id) and e.field in choices.get(e.document_id,set()):
            annotations.setdefault((e.document_id,e.field),{"document_id":e.document_id,"field":e.field,
                "outcome":e.outcome,"event_id":e.event_id})
    current_notes=[annotations[k] for k in sorted(annotations)]
    checks = [str(c["check_name"]) for c in case.verification_checklist if c.get("check_name")]
    manifest = build_manifest(case.case_id, case.bgv_type, case.vendor_name, run.run_id, docs, run.report, checks)
    return {**manifest, "sharing_mode":policy.MODE, "purpose":"Authorized independent vendor review; no AI clearance.",
            "form_digest":fingerprint(sub.form_data), "reference_form":policy.reference_form(sub.form_data),
            "hr_review":current_notes}

def fresh(db, case, h, expected):
    if (not h or h.manifest.get("sharing_mode") != policy.MODE or
            h.fingerprint != expected or fingerprint(h.manifest) != expected or
            fingerprint(current_manifest(db, case)) != expected):
        raise HTTPException(409, "Approved inventory or review is no longer current.")
    return h

def blocked_prior(db, cid):
    row = db.get(ClosureCase, cid)
    h = db.get(VendorHandoff, cid)
    return bool(db.get(OriginalVendorGrant,cid) or (row and (row.grant_id or row.revoked or row.closed_at or row.signed_report_id or row.items))
                or (h and h.stage in ("Handoff recorded", "Response received"))
                or db.scalar(select(EmailLog.email_id).where(EmailLog.case_id==cid,
                   EmailLog.event.in_(["vendor_invitation","signed_report_request"])).limit(1)))

def actions(db, case, enabled=True):
    if not enabled or blocked_prior(db,case.case_id):return []
    try:
        m=current_manifest(db,case)
    except HTTPException:return []
    h=db.get(VendorHandoff,case.case_id)
    digest=fingerprint(m)
    return [] if h and h.fingerprint==digest and h.stage=="Prepared" else [(policy.ACTION,digest)]

def prepare(db,cid,expected=None):
    from backend.utils.closure_service import lock_case, freeze_guard
    case=lock_case(db,cid)
    freeze_guard(db,cid)
    if blocked_prior(db,cid):
        raise HTTPException(409,"An earlier grant or vendor send exists; automatic replacement is not permitted.")
    manifest=current_manifest(db,case);digest=fingerprint(manifest)
    if expected is not None and expected!=digest:
        raise HTTPException(409,"Review changed; prepare the current package.")
    h=db.get(VendorHandoff,cid)
    if h and h.fingerprint==digest and h.stage=="Prepared":return h
    checks=[{"check_name":name,"state":"Pending","note":""} for name in manifest["checks"]]
    if h is None:
        h=VendorHandoff(case_id=cid,stage="Prepared",manifest=manifest,fingerprint=digest,checks=checks)
        db.add(h);db.flush()
    else:
        h.stage,h.manifest,h.fingerprint,h.checks="Prepared",manifest,digest,checks
    vendor.event(db,h,"Original document package prepared locally",{"fingerprint":digest,"workflow_run_id":manifest["workflow_run_id"]})
    db.commit()
    return h

def bound_grant(db,case,row):
    grant=db.get(OriginalVendorGrant,case.case_id)
    if (not grant or not row or row.grant_id!=grant.grant_id or row.fingerprint!=grant.fingerprint
            or case.vendor_name!=grant.vendor or policy.configured_recipient(case.vendor_name,case.vendor_email)!=grant.recipient):
        raise HTTPException(409,"Original vendor authorization or registered recipient changed.")
    return grant

def ready(db,row):
    case=db.get(VerificationCase,row.case_id)
    control=db.get(AgentControl,1);enrollment=db.get(AgentEnrollment,row.case_id)
    try:
        if not case:return False
        bound_grant(db,case,row)
        return bool(control and control.enabled and enrollment and enrollment.enabled
                    and sending_enabled() and token_path().is_file())
    except HTTPException:return False

def registered_recipient(db,case):
    from backend.utils.original_case_email_policy import matches
    binding=db.get(OriginalCaseEmailRoute,case.case_id)
    if binding and not matches(case,binding):
        return None
    return policy.configured_recipient(case.vendor_name,case.vendor_email)

def approve(db,case,expected,recipient,authority,note,actor):
    from backend.utils.closure_service import SECRET
    cid=case.case_id
    require_original(db,cid)
    if blocked_prior(db,cid):raise HTTPException(409,"Earlier vendor sharing exists; cannot replace it.")
    h=fresh(db,case,db.get(VendorHandoff,cid),expected)
    if h.stage!="Prepared":raise HTTPException(409,"Prepare the current package first.")
    target=registered_recipient(db,case)
    if not target or target!=recipient:raise HTTPException(409,"Registered vendor email is not separately authorized.")
    if not 5<=len(authority.strip())<=200 or not 5<=len(note.strip())<=500:
        raise HTTPException(400,"Document an authority reference and HR review note.")
    enrollment=db.get(AgentEnrollment,cid)
    if not enrollment or not enrollment.enabled:
        raise HTTPException(409,"Enable the case agent before vendor approval.")
    try:
        grant_id=str(uuid4());secret=SECRET.read_bytes()
        token=vendor_token(secret,cid,grant_id);code=policy.access_code(secret,cid,grant_id)
        items=make_items(h.manifest,db.get(WorkflowRun,h.manifest["workflow_run_id"]).report)
    except (OSError,ValueError):
        raise HTTPException(409,"Vendor grant prerequisites unavailable; inspect secret and checklist.") from None
    r=db.get(ClosureCase,cid)
    if r is None:
        r=ClosureCase(case_id=cid,test_to="",test_cc="",items=[])
        db.add(r)
    r.grant_id=grant_id;r.token_hash=digest_token(token);r.fingerprint=expected
    r.expires_at=now()+timedelta(days=7);r.items=items;r.updated_at=now()
    db.add(OriginalVendorGrant(case_id=cid,grant_id=grant_id,fingerprint=expected,vendor=case.vendor_name,
        recipient=target,approved_by=actor,authority_reference=authority.strip(),review_note=note.strip(),
        code_hash=policy.code_digest(code)))
    h.stage="Approved"
    vendor.event(db,h,"Original vendor sharing approved",{"fingerprint":expected,"grant_id":grant_id})
    db.commit()

def code_for(db,case,row):
    from backend.utils.closure_service import SECRET
    grant=bound_grant(db,case,row)
    if row.revoked or row.closed_at or not row.expires_at or row.expires_at<=now():
        raise HTTPException(409,"Grant is inactive.")
    fresh(db,case,db.get(VendorHandoff,case.case_id),row.fingerprint)
    try:code=policy.access_code(SECRET.read_bytes(),row.case_id,row.grant_id)
    except (OSError,ValueError):raise HTTPException(409,"Access secret unavailable.") from None
    if not policy.code_matches(code,grant.code_hash):
        raise HTTPException(409,"Access secret changed.")
    return code

def validate_original_report(data):
    import pymupdf
    from backend.utils.vendor_handoff import MAX_REPORT_BYTES
    import hashlib
    if not data or len(data)>MAX_REPORT_BYTES or not data.startswith(b"%PDF-"):
        raise ValueError("Upload a PDF report of at most 10 MiB.")
    try:
        with pymupdf.open(stream=data,filetype="pdf") as doc:
            if doc.needs_pass or not doc.page_count:raise ValueError
    except Exception:
        raise ValueError("PDF unreadable or encrypted.") from None
    return hashlib.sha256(data).hexdigest()
