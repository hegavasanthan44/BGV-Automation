"""Reuse the serialized correction request state and its private test-only email queue."""
from datetime import timedelta
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select
from backend.models.correction import DocumentCorrection
from backend.models.candidate_models import CandidateSubmission
from backend.models.document_review import DocumentReview
from backend.models.candidate_models import CandidateDocument
from backend.models.vendor_handoff import now
from backend.routes import vendor
from backend.utils import closure_service as cl
from backend.utils.correction_guard import active_correction
from backend.utils.correction_policy import correction_token,digest_token,may_request
from backend.utils.discrepancy_policy import summarize_review,compare_snapshots
from backend.utils.form_revision_policy import LABELS,form_bytes,digest,read_field,revise,options

from backend.utils.bgv_pdf_service import sync_form

KIND="Form field correction"
def is_form(r):
    return bool((r.prior_snapshot or {}).get("phase17"))

def reviews(db,cid):
    return [dict(x) for x in db.execute(select(CandidateDocument.document_id,CandidateDocument.document_type,
              DocumentReview.result,DocumentReview.reviewed_at).join(DocumentReview,
              CandidateDocument.document_id==DocumentReview.document_id).where(CandidateDocument.case_id==cid)).mappings()]

def option_data(db,cid):
    sub=db.get(CandidateSubmission,cid)
    if not sub or not sub.submitted_at:return {"fields":[],"form_digest":None}
    return {"fields":options(sub.form_data,reviews(db,cid)),"form_digest":digest(sub.form_data)}

def request_form(db,cid,field,expected,expected_form,reason,actor):
    case=cl.lock_case(db,cid);row=cl.row_for(db,cid);h=vendor.get_row(db,cid)
    if not may_request(row.closed_at,row.signed_report_id,cl.mail_row(db,row,cl.SIGNED),
                       active_correction(db,cid),row.revoked) or not cl.eligible(db,row):
        raise HTTPException(409,"Correction unavailable; inspect current approvals and owned test email configuration.")
    if not row.grant_id and h.stage not in ("Prepared","Approved"):
        raise HTTPException(409,"Only Phase 10 managed handoffs are supported.")
    if row.grant_id and (h.stage not in ("Approved","Handoff recorded") or row.fingerprint!=expected):
        raise HTTPException(409,"Current grant is not eligible.")
    vendor.fresh(db,case,h,expected)
    sub=db.get(CandidateSubmission,cid)
    if not sub or not sub.submitted_at or digest(sub.form_data)!=expected_form:
        raise HTTPException(409,"Saved form changed; reload and review.")
    items=reviews(db,cid)
    if field not in {x["field"] for x in options(sub.form_data,items)}:
        raise HTTPException(409,"No current supported text difference for that field.")
    reason=reason.strip()
    if not reason or len(reason)>500:raise HTTPException(400,"Enter a specific fictional correction reason.")
    rid=str(uuid4())
    try:token=correction_token(cl.SECRET.read_bytes(),cid,rid)
    except (OSError,ValueError):raise HTTPException(409,"Agent secret unavailable.")
    prior={"grant_id":row.grant_id,"fingerprint":h.fingerprint,"stage":h.stage,"manifest":h.manifest,
           "items":row.items,"vendor_checks":h.checks,"vendor_reference":h.vendor_reference,
           "case_verification_checklist":case.verification_checklist,"prior_overall_status":case.overall_status,
           "phase17":{"field":field,"old_value":read_field(sub.form_data,field),"old_form_digest":expected_form,
                      "old_reviews":[{**x,"reviewed_at":x["reviewed_at"].isoformat()} for x in items]}}
    db.add(DocumentCorrection(request_id=rid,case_id=cid,state="Requested",reason=reason,
          document_id=rid,document_type=KIND,original_filename="Submitted form snapshot (JSON)",
          original_sha256=expected_form,original_content=form_bytes(sub.form_data),original_review=None,
          prior_snapshot=prior,requested_by=actor[:64],token_hash=digest_token(token),expires_at=now()+timedelta(days=7)))
    row.revoked=True;row.updated_at=now();case.overall_status="Correction requested"
    vendor.event(db,h,"Phase 17 form correction requested",{"request_id":rid,"field":field})
    db.commit();return rid

def portal_data(db,case,r):
    meta=r.prior_snapshot["phase17"]
    sub=db.get(CandidateSubmission,case.case_id)
    if not sub or digest(sub.form_data)!=meta["old_form_digest"]:
        raise HTTPException(409,"Saved form changed; contact recruiter.")
    return {"kind":"form","field":meta["field"],"field_label":LABELS[meta["field"]],
            "saved_value":meta["old_value"]}

def submit_form(db,case,row,r,value):
    if not is_form(r):raise HTTPException(400,"This link requires a document replacement.")
    h=vendor.get_row(db,case.case_id)
    if (h.fingerprint!=r.prior_snapshot["fingerprint"] or row.grant_id!=r.prior_snapshot["grant_id"]
            or row.closed_at or row.signed_report_id or cl.mail_row(db,row,cl.SIGNED)):
        raise HTTPException(409,"Snapshot or signed-report stage changed.")
    meta=r.prior_snapshot["phase17"]
    sub=db.get(CandidateSubmission,case.case_id)
    if not sub or not sub.submitted_at or digest(sub.form_data)!=meta["old_form_digest"]:
        raise HTTPException(409,"Saved form changed; contact recruiter.")
    try:updated=revise(sub.form_data,meta["field"],value)
    except ValueError as exc:raise HTTPException(400,str(exc)) from None
    # Archive all earlier review observations, retain files and invalidate every cached comparison.
    old=reviews(db,case.case_id)
    archived=meta["old_reviews"]
    if [(x["document_id"],x["result"],x["reviewed_at"].isoformat()) for x in sorted(old,key=lambda x:x["document_id"])] != [(x["document_id"],x["result"],x["reviewed_at"]) for x in sorted(archived,key=lambda x:x["document_id"])]:
        raise HTTPException(409,"Review changed during correction; inspect case.")
    for x in old:db.delete(db.get(DocumentReview,x["document_id"]))
    sub.form_data=updated;sub.updated_at=now()
    meta={**meta,"new_value":read_field(updated,meta["field"]),"new_form_digest":digest(updated),"revised_form":updated}
    prior_pdf=sync_form(db,case,updated,revision=True)
    if prior_pdf is not None:meta["prior_generated_pdf"]=prior_pdf
    r.prior_snapshot={**r.prior_snapshot,"phase17":meta}
    r.state="Replaced";r.replaced_at=now()
    # Reset current grant, never restore old access or vendor results.
    row.grant_id=None;row.token_hash=None;row.fingerprint=None;row.expires_at=None
    row.revoked=False;row.items=[];row.updated_at=now()
    h.stage="Prepared";h.vendor_reference=None
    h.checks=[{"check_name":n,"state":"Pending","note":""} for n in h.manifest["checks"]]
    case.verification_checklist=[{**x,"vendor_status":"Pending","vendor_comments":None} for x in case.verification_checklist]
    case.vendor_status="Not Started";case.document_status="Received";case.signed_report_status="Pending";case.overall_status="Awaiting AI Review"
    vendor.event(db,h,"Phase 17 form revision received",{"request_id":r.request_id,"field":meta["field"]})
    db.commit()

def capture_workflow(db,cid,form,run_id,created):
    """Under case lock, retain first completed workflow for latest matching form revision."""
    db.flush()
    for r in db.scalars(select(DocumentCorrection).where(DocumentCorrection.case_id==cid,
                         DocumentCorrection.document_type==KIND,DocumentCorrection.state=="Replaced")
                         .order_by(DocumentCorrection.replaced_at.desc())):
        meta=r.prior_snapshot["phase17"]
        if meta.get("new_form_digest")!=digest(form):continue
        if "first_run" in meta:break
        current={x["document_id"]:x for x in reviews(db,cid)}
        comparisons=[]
        for x in meta["old_reviews"]:
            new=current.get(x["document_id"])
            if new:
                comparisons.append({"document":x["document_type"],**compare_snapshots(
                    summarize_review(x["result"],x["document_type"]),summarize_review(new["result"],new["document_type"]))})
        r.prior_snapshot={**r.prior_snapshot,"phase17":{**meta,"first_run":run_id,
                                  "first_run_at":created.isoformat(),"comparisons":comparisons}}
        break

def history(r):
    m=r.prior_snapshot["phase17"]
    return {"field":LABELS[m["field"]],"old_value":m["old_value"],"new_value":m.get("new_value"),
            "first_run":m.get("first_run"),"first_run_at":m.get("first_run_at"),"comparisons":m.get("comparisons",[])}
# PHASE19_2_INTEGRATION
