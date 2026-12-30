"""Explicit metadata selections; no binary content, tokens, exported form payloads or raw email bodies."""
from collections import defaultdict
from datetime import datetime,timezone
from fastapi import HTTPException
from sqlalchemy import select
from backend.models.db_models import VerificationCase as Case
from backend.models.candidate_models import CandidateSubmission as Sub,CandidateDocument as Doc
from backend.models.document_review import DocumentReview as Review
from backend.models.workflow_run import WorkflowRun as Run
from backend.models.company_policy import CaseCompanyPolicy
from backend.models.vendor_handoff import VendorHandoff as Handoff,VendorEvent,VendorReport
from backend.models.closure import ClosureCase as Closure,ClosureEmailCC
from backend.models.correction import DocumentCorrection as Correction
from backend.models.email_log import EmailLog as Email
from backend.models.agent import AgentJob,AgentEnrollment
from backend.models.upload_check import UploadCheck,CandidateActivity
from backend.utils.company_policy import metadata
from backend.utils.case_workspace_policy import make_progress,document_view,correction_view,overview_summary,safe_text,local_time
from backend.utils.role_email_service import safe_status
from backend.utils import original_case_email_service as original_mail
from backend.utils.ai_review_colours import checklist_rows,colour_counts
from backend.models.hr_comparison import HRComparisonReview as HR
from backend.utils.case_journey import journey,hr_evidence_context,hr_annotation_summary

LIMIT=200
CASE_LIMIT=1000
def rows(db,q):return [dict(r) for r in db.execute(q).mappings()]
def grouped(values):
    out=defaultdict(list)
    for x in values:out[x["case_id"]].append(x)
    return out
def one(values):return values[0] if values else None

def case_columns():
    return select(Case.case_id,Case.candidate_name,Case.bgv_type,Case.vendor_name,Case.overall_status,
        Case.document_checklist,Case.created_at,CaseCompanyPolicy.snapshot.label("policy")).outerjoin(
        CaseCompanyPolicy,CaseCompanyPolicy.case_id==Case.case_id)
def cohort(db,cases):
    ids=[x["case_id"] for x in cases]
    if not ids:return {}
    queries={
        "subs":select(Sub.case_id,Sub.submitted_at,Sub.updated_at).where(Sub.case_id.in_(ids)),
        "docs":select(Doc.case_id,Doc.document_id,Doc.document_type,Doc.filename,Doc.uploaded_at).where(Doc.case_id.in_(ids)),
        "reviews":select(Review.case_id,Review.document_id,Review.reviewed_at).where(Review.case_id.in_(ids)),
        "runs":select(Run.case_id,Run.run_id,Run.created_at,Run.report["analyzed_documents"].as_integer().label("analyzed"),
                      Run.report["documents"].label("documents")).where(Run.case_id.in_(ids)).distinct(Run.case_id).order_by(Run.case_id,Run.created_at.desc(),Run.run_id.desc()),
        "handoffs":select(Handoff.case_id,Handoff.stage,Handoff.fingerprint,Handoff.manifest["workflow_run_id"].astext.label("run_id")).where(Handoff.case_id.in_(ids)),
        "closures":select(Closure.case_id,Closure.grant_id,Closure.fingerprint,Closure.revoked,Closure.items,
                    Closure.signed_report_id,Closure.closed_at,Closure.closed_by).where(Closure.case_id.in_(ids)),
        "active":select(Correction.case_id,Correction.state).where(Correction.case_id.in_(ids),Correction.state=="Requested")}
    data={k:grouped(rows(db,q)) for k,q in queries.items()}
    for items in data["runs"].values():
        for x in items:x["report"]={"analyzed_documents":x.pop("analyzed"),"documents":[{"document_id":y.get("document_id")} for y in (x.pop("documents") or [])]}
    return data

def identity(c):
    try:
        m=metadata(c.get("policy"),c["bgv_type"],c["vendor_name"])
        ready=m.get("collection_ready",False) and (bool(c.get("policy")) or c["case_id"].startswith("PWC-BGV-"))
        if c.get("policy"):
            ready=ready and c["policy"].get("workflow_type")==c["bgv_type"] and c["policy"].get("vendor_name")==c["vendor_name"]
    except (KeyError,TypeError,ValueError):
        m={"company_name":"Unknown policy","profile_id":None};ready=False
    return {"case_id":c["case_id"],"candidate":safe_text(c["candidate_name"],150),"company":safe_text(m["company_name"]),
            "vendor":safe_text(c["vendor_name"]),"bgv_type":safe_text(c["bgv_type"]),"profile":safe_text(m.get("profile_id")),
            "registered":local_time(c["created_at"]),"collection_ready":bool(ready)}

def progress(c,d,exact=None):
    cid=c["case_id"];p=identity(c)
    values={k:one(d[k][cid]) for k in ("subs","runs","handoffs","closures")}
    return {**p,**make_progress(c,values["subs"],d["docs"][cid],d["reviews"][cid],values["runs"],
        values["handoffs"],values["closures"],d["active"][cid],p["collection_ready"],exact)}

def overview(db):
    cases=rows(db,case_columns().order_by(Case.created_at.desc(),Case.case_id).limit(CASE_LIMIT+1))
    if len(cases)>CASE_LIMIT:raise HTTPException(422,"More than 1,000 cases. Use the existing filtered monitoring workspace.")
    d=cohort(db,cases)
    out=[progress(c,d) for c in cases]
    return {"generated_at":local_time(datetime.now(timezone.utc)),"summary":overview_summary(out),"cases":out,
            "scope":"Saved-record overview; open individual case for exact package freshness."}

def detail(db,cid):
    cases=rows(db,case_columns().where(Case.case_id==cid))
    if not cases:raise HTTPException(404,"Case not found.")
    c=cases[0];d=cohort(db,cases)
    h=one(d["handoffs"][cid]);cl=one(d["closures"][cid]);run=one(d["runs"][cid]);sub=one(d["subs"][cid])
    from backend.utils import original_vendor_service as ov
    original_mode=ov.is_original_case(db,cid)
    exact=False
    if h:
        from backend.routes import vendor
        try:
            (ov.fresh if original_mode else vendor.fresh)(db,db.get(Case,cid),db.get(Handoff,cid),h["fingerprint"]);exact=True
        except HTTPException:pass
    p=progress(c,d,exact)
    p["form_saved"]=bool(sub)
    # Explicit selects; no document binary or access link. Form is used below only to bind current HR notes.
    reviews=rows(db,select(Review.document_id,Review.result,Review.reviewed_at).where(Review.case_id==cid))
    review_by={x["document_id"]:x for x in reviews}
    items=(cl or {}).get("items") or []
    item_by={x.get("id"):x for x in items}
    documents=[document_view(x,review_by.get(x["document_id"]),item_by.get("doc:"+x["document_id"])) for x in d["docs"][cid]]
    upload_checks=rows(db,select(UploadCheck.document_id,UploadCheck.expected,UploadCheck.detected,
        UploadCheck.filename_hint,UploadCheck.outcome,UploadCheck.created_at).where(UploadCheck.case_id==cid)
        .order_by(UploadCheck.created_at.desc()).limit(LIMIT))
    check_by={x["document_id"]:x for x in reversed(upload_checks) if x["document_id"]}
    for doc in documents:
        check=check_by.get(doc["document_id"])
        doc["upload_check"]=check["outcome"] if check else "Not checked at upload"
        doc["upload_detected"]=check["detected"] if check else "—"
        doc["filename_hint"]=check["filename_hint"] if check else "—"
    # Select private reference/hash metadata only for current-evidence HR note labels.
    # Do not send form data, evidence digests or comments to the checklist.
    contexts={}
    if p["submitted"] and reviews:
        form=db.scalar(select(Sub.form_data).where(Sub.case_id==cid))
        hashes=rows(db,select(Doc.document_id,Doc.sha256).where(Doc.case_id==cid))
        for doc in hashes:
            ctx=hr_evidence_context(cid,doc,review_by.get(doc["document_id"]),form)
            if ctx:
                contexts[doc["document_id"]]=ctx
    annotations=[]
    if contexts:
        keys=[x["evidence_key"] for x in contexts.values()]
        annotations=rows(db,select(HR.document_id,HR.evidence_key,HR.field,HR.outcome)
            .where(HR.case_id==cid,HR.evidence_key.in_(keys),HR.field.in_(("full_name","date_of_birth")))
            .distinct(HR.document_id,HR.evidence_key,HR.field)
            .order_by(HR.document_id,HR.evidence_key,HR.field,HR.created_at.desc(),HR.event_id.desc()))
    grouped_annotations=defaultdict(list)
    for annotation in annotations:
        grouped_annotations[annotation["document_id"]].append(annotation)
    for doc in documents:
        did=doc["document_id"]
        doc["hr_review"]=hr_annotation_summary(contexts.get(did),grouped_annotations[did])
    documents.sort(key=lambda x:(x["category"],x["filename"]))
    raw_checklist=c["document_checklist"] if isinstance(c["document_checklist"],dict) else {}
    checklist={k:[safe_text(label) for label in raw_checklist[k] if isinstance(label,str)]
               if isinstance(raw_checklist.get(k),list) else [] for k in ("mandatory","conditional","optional")}
    ai_rows=checklist_rows(checklist,documents,p["workflow_current"],p["package_current"],upload_checks)
    hr_by_id={x["document_id"]:x["hr_review"] for x in documents}
    for row in ai_rows:
        row["hr_review"]=hr_by_id.get(row["document_id"],{"status":"—","recorded":0,"eligible":0})
    vendor_items=[{"kind":safe_text(i.get("kind")),"label":safe_text(i.get("label")),
                   "status":safe_text(i.get("state")),"comment":safe_text(i.get("comment"))} for i in items]
    # Legacy tracking is not equivalent to human Passed status.
    if not items and h:
        raw=db.scalar(select(Handoff.checks).where(Handoff.case_id==cid)) or []
        vendor_items=[{"kind":"Legacy check tracking","label":safe_text(i.get("check_name")),
                       "status":safe_text(i.get("state")),"comment":safe_text(i.get("note"))} for i in raw]
    corrections=rows(db,select(Correction.request_id,Correction.state,Correction.document_type,Correction.original_filename,
        Correction.replacement_filename,Correction.created_at,Correction.replaced_at,Correction.reason,Correction.prior_snapshot)
        .where(Correction.case_id==cid).order_by(Correction.created_at.desc()).limit(LIMIT+1))
    corrections_truncated=len(corrections)>LIMIT
    revisions=[correction_view(x) for x in corrections[:LIMIT]]
    emails=rows(db,select(Email.event,Email.recipient,ClosureEmailCC.cc,Email.subject,Email.status,Email.created_at,Email.updated_at)
        .outerjoin(ClosureEmailCC,ClosureEmailCC.email_id==Email.email_id).where(Email.case_id==cid).order_by(Email.created_at.desc()).limit(LIMIT+1))
    email_truncated=len(emails)>LIMIT
    messages=[{"event":safe_text(x["event"]),"subject":safe_text(x["subject"]),"to":safe_text(x["recipient"]),
               "cc":safe_text(x["cc"]),"status":safe_text(x["status"]),"created_at":local_time(x["created_at"]),
               "updated_at":local_time(x["updated_at"])} for x in emails[:LIMIT]]
    reports=rows(db,select(VendorReport.report_id,VendorReport.filename,VendorReport.sha256,VendorReport.created_at)
                 .where(VendorReport.case_id==cid).order_by(VendorReport.created_at.desc()).limit(LIMIT+1))
    report_truncated=len(reports)>LIMIT
    signed=next((x for x in reports if x["report_id"]==(cl or {}).get("signed_report_id")),None)
    if not signed and cl and cl.get("signed_report_id"):
        signed=one(rows(db,select(VendorReport.report_id,VendorReport.filename,VendorReport.sha256,VendorReport.created_at)
                    .where(VendorReport.case_id==cid,VendorReport.report_id==cl["signed_report_id"])))
    signed_info=({"filename":safe_text(signed["filename"]),"sha256":safe_text(signed["sha256"]),
                  "stored_at":local_time(signed["created_at"])} if signed else None)
    events=[]
    def add(t,module,event,status="Recorded",actor=None):
        if t:
            item={"time":local_time(t),"module":module,"event":safe_text(event),"status":safe_text(status)}
            if actor:item["actor"]=safe_text(actor)
            events.append(item)
    add(c["created_at"],"Recruiter","Case registered")
    if sub:
        add(sub.get("submitted_at"),"Candidate","Final submission","Submitted")
    form_events=rows(db,select(CandidateActivity.created_at).where(CandidateActivity.case_id==cid)
        .order_by(CandidateActivity.created_at.desc()).limit(LIMIT))
    for event in form_events:add(event["created_at"],"Candidate","Digital form saved","Saved")
    if sub and not form_events and not sub.get("submitted_at"):
        add(sub.get("updated_at"),"Candidate","Digital form saved","Saved")
    for check in upload_checks:
        add(check["created_at"],"Upload check",check["expected"]+" → "+check["detected"],check["outcome"])
    for x in d["docs"][cid]:add(x["uploaded_at"],"Candidate",x["document_type"],"Uploaded")
    for x in reviews:add(x["reviewed_at"],"AI review","Current document observation saved","Saved")
    for x in revisions:
        add(x["requested_at"],"Correction",x["field"]+" correction requested")
        add(x["completed_at"],"Correction",x["field"]+" correction received")
    for x in rows(db,select(Run.created_at,Run.status).where(Run.case_id==cid).order_by(Run.created_at.desc()).limit(LIMIT)):
        add(x["created_at"],"LangGraph","Workflow report saved",x["status"])
    jobs=rows(db,select(AgentJob.updated_at,AgentJob.action,AgentJob.state,AgentJob.detail,AgentJob.attempts)
             .where(AgentJob.case_id==cid).order_by(AgentJob.updated_at.desc()).limit(LIMIT))
    for x in jobs:
        add(x["updated_at"],"Agent",x["action"],x["state"])
    for x in messages:add(x["updated_at"],"Email",x["event"],x["status"])
    for x in rows(db,select(VendorEvent.created_at,VendorEvent.event).where(VendorEvent.case_id==cid).order_by(VendorEvent.created_at.desc()).limit(LIMIT)):
        add(x["created_at"],"Vendor",x["event"])
    for x in reports[:LIMIT]:add(x["created_at"],"Vendor","Report stored")
    for event in rows(db,select(HR.created_at,HR.field,HR.outcome,HR.reviewer_name)
        .where(HR.case_id==cid).order_by(HR.created_at.desc(),HR.event_id.desc()).limit(LIMIT)):
        # No original values, free-text comments, IDs, or evidence digests in the timeline.
        add(event["created_at"],"HR comparison",event["field"].replace("_"," ").title()+" interpretation saved",event["outcome"],actor=event["reviewer_name"])
    if cl:add(cl.get("closed_at"),"Recruiter","Final closure recorded")
    events.sort(key=lambda x:x["time"],reverse=True)
    e=db.get(AgentEnrollment,cid)
    if e:add(e.created_at,"Agent","Case enrolled","Enabled" if e.enabled else "Paused")
    events.sort(key=lambda x:x["time"],reverse=True)
    return {"generated_at":local_time(datetime.now(timezone.utc)),"case":p,
            "journey":journey(p,signed_info,bool(cl and cl.get("signed_report_id") and not signed)),
            "workflow":{"run_id":run["run_id"] if run else None,"saved_at":local_time(run["created_at"]) if run else None},
            "documents":documents,"ai_checklist":ai_rows,"ai_review_counts":colour_counts(ai_rows),"agent_jobs":[{**x,"updated_at":local_time(x["updated_at"])} for x in jobs],
            "upload_checks":[{**x,"created_at":local_time(x["created_at"])} for x in upload_checks],"vendor_items":vendor_items,"corrections":revisions,"messages":messages,
            "signed_report":signed_info,"signed_report_record_missing":bool(cl and cl.get("signed_report_id") and not signed),
            "vendor_stage":h["stage"] if h else "Not prepared","closed_at":local_time((cl or {}).get("closed_at")),
            "closed_by":safe_text((cl or {}).get("closed_by")),"timeline":events[:LIMIT],
            "original_vendor_mode":original_mode,"routing_mode":("original_case" if original_mail.valid(db,db.get(Case,cid)) else "original_case_blocked") if original_mail.registered(db,cid) else safe_status(db,cid)["mode"],"agent_enrolled":bool(e),"agent_enabled":bool(e and e.enabled),
            "limits":{"recent_records_per_section":LIMIT,"corrections_truncated":corrections_truncated,"messages_truncated":email_truncated,
                      "reports_truncated":report_truncated,"timeline_is_partial":True}}
