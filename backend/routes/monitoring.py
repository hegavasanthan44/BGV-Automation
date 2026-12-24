"""Read-only consolidated reporting; no agent actions or data export of personal fields."""
from datetime import date, datetime, time, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select, text, or_
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models.db_models import VerificationCase as Case
from backend.models.candidate_models import CandidateSubmission as Submission, CandidateDocument as Document
from backend.models.document_review import DocumentReview as Review
from backend.models.workflow_run import WorkflowRun as Run
from backend.models.agent import AgentControl, AgentEnrollment as Enrollment, AgentJob as Job
from backend.models.email_log import EmailLog as Email
from backend.models.vendor_handoff import VendorHandoff as Handoff, VendorEvent, VendorReport
from backend.utils.monitoring_metrics import IST, STAGES, build_snapshot, local_time, as_utc
from backend.utils.monitoring_export import excel_bytes, pdf_bytes

router = APIRouter(prefix="/monitoring", tags=["Read-only monitoring - fictional prototype"])
MAX_CASES=1000
MAX_EVENTS=200

def read_only(db):
    # Both statements apply to this PostgreSQL transaction; no writes or side effects.
    db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))

def filters(start: date | None = None, end: date | None = None,
            bgv_type: str | None = Query(None,max_length=50), vendor: str | None = Query(None,max_length=150),
            stage: str | None = Query(None,max_length=80)):
    if start and end and start>end:
        raise HTTPException(400,"Start date must not be after end date.")
    if end==date.max:
        raise HTTPException(400,"End date out of range.")
    if stage and stage not in STAGES:
        raise HTTPException(400,"Unknown monitoring stage.")
    return {"start":start.isoformat() if start else None,"end":end.isoformat() if end else None,
            "bgv_type":bgv_type,"vendor":vendor,"stage":stage}

def rows(db, statement):
    return [dict(r) for r in db.execute(statement).mappings()]

def snapshot(db, f):
    q=select(Case.case_id, Case.bgv_type, Case.vendor_name.label("vendor"), Case.created_at,
             Case.overall_status.label("stored_case_status"), Case.document_checklist)
    if f["start"]:
        q=q.where(Case.created_at>=datetime.combine(date.fromisoformat(f["start"]),time.min,IST))
    if f["end"]:
        q=q.where(Case.created_at<datetime.combine(date.fromisoformat(f["end"])+timedelta(days=1),time.min,IST))
    if f["bgv_type"]: q=q.where(Case.bgv_type==f["bgv_type"])
    if f["vendor"]: q=q.where(Case.vendor_name==f["vendor"])
    cases=rows(db,q.order_by(Case.created_at.desc(),Case.case_id).limit(MAX_CASES+1))
    if len(cases)>MAX_CASES:
        raise HTTPException(422,"More than 1,000 cases in cohort. Narrow the date range, vendor or BGV type.")
    for c in cases:
        c["mandatory"]=(c.pop("document_checklist") or {}).get("mandatory",[])
    ids=[c["case_id"] for c in cases]
    data={"cases":cases}
    # Explicit column selections: no uploaded bytes/form data, tokens, emails or raw extracted values.
    queries={
        "submissions":select(Submission.case_id,Submission.submitted_at).where(Submission.case_id.in_(ids)),
        "documents":select(Document.case_id,Document.document_id,Document.document_type).where(Document.case_id.in_(ids)),
        "reviews":select(Review.case_id,Review.document_id,Review.reviewed_at,
            Review.result["provider"].astext.label("provider"),
            or_(Review.result["type_observation"].astext=="Different label",
                Review.result["comparisons"].contains([{"observation":"Value differs"}])).label("difference"))
            .where(Review.case_id.in_(ids)),
        "runs":select(Run.case_id,Run.run_id,Run.created_at,
            Run.report["analyzed_documents"].as_integer().label("analyzed"),
            Run.report["documents"].label("documents")).where(Run.case_id.in_(ids)),
        "jobs":select(Job.case_id,Job.action,Job.state,Job.created_at,Job.updated_at).where(Job.case_id.in_(ids)),
        "emails":select(Email.case_id,Email.event,Email.status,Email.created_at,Email.updated_at).where(Email.case_id.in_(ids)),
        "handoffs":select(Handoff.case_id,Handoff.stage,Handoff.manifest["workflow_run_id"].astext.label("run_id"),
            Handoff.checks).where(Handoff.case_id.in_(ids)),
        "enrollments":select(Enrollment.case_id,Enrollment.enabled).where(Enrollment.case_id.in_(ids)),
        "reports":select(VendorReport.case_id).where(VendorReport.case_id.in_(ids))}
    for key,query in queries.items():
        data[key]=rows(db,query) if ids else []
    # Strip filenames, notes and other non-metric data before passing to aggregation.
    for run in data["runs"]:
        run["documents"]=[{"document_id":d.get("document_id")} for d in (run["documents"] or [])]
    for handoff in data["handoffs"]:
        handoff["open_checks"]=sum(c.get("state")!="Response received" for c in (handoff.pop("checks") or []))
    result=build_snapshot(data,f,datetime.now(timezone.utc))
    control=db.get(AgentControl,1)
    result["agent"]={"enabled":bool(control and control.enabled),
                     "heartbeat":local_time(control.heartbeat) if control else None,
                     "worker_recent":bool(control and control.heartbeat and datetime.now(timezone.utc)-as_utc(control.heartbeat)<timedelta(minutes=2))}
    return result

@router.get("/options")
def options(db: Session=Depends(get_db)):
    read_only(db)
    types=list(db.scalars(select(Case.bgv_type).distinct().order_by(Case.bgv_type)))
    vendors=list(db.scalars(select(Case.vendor_name).distinct().order_by(Case.vendor_name)))
    return {"bgv_types":types,"vendors":vendors,"stages":STAGES}

@router.get("/overview")
def overview(f: dict=Depends(filters),db: Session=Depends(get_db)):
    read_only(db)
    return snapshot(db,f)

@router.get("/cases/{cid}/timeline")
def timeline(cid: str,db: Session=Depends(get_db)):
    read_only(db)
    created=db.scalar(select(Case.created_at).where(Case.case_id==cid))
    if created is None:
        raise HTTPException(404,"Case not found.")
    events=[{"time":local_time(created),"module":"Recruiter","event":"Case registered","status":"Recorded"}]
    def add(q,model_time,module,event,status):
        # Only the latest record states are available, not a complete audit history.
        for r in rows(db,q.order_by(model_time.desc()).limit(MAX_EVENTS)):
            events.append({"time":local_time(r["time"]),"module":module,
                           "event":r.get("event",event),"status":r.get("status",status)})
    s=db.scalar(select(Submission.submitted_at).where(Submission.case_id==cid))
    if s: events.append({"time":local_time(s),"module":"Candidate","event":"Final submission","status":"Submitted"})
    add(select(Document.uploaded_at.label("time"),Document.document_type.label("event")).where(Document.case_id==cid),
        Document.uploaded_at,"Candidate","Document uploaded","Uploaded")
    add(select(Review.reviewed_at.label("time"),Review.result["provider"].astext.label("status")).where(Review.case_id==cid),
        Review.reviewed_at,"Document review","Latest document analysis","Saved")
    add(select(Run.created_at.label("time"),Run.status).where(Run.case_id==cid),Run.created_at,"LangGraph","Workflow report saved","Saved")
    add(select(Job.updated_at.label("time"),Job.action.label("event"),Job.state.label("status")).where(Job.case_id==cid),
        Job.updated_at,"Agent","Task updated","Recorded")
    add(select(Email.updated_at.label("time"),Email.event,Email.status).where(Email.case_id==cid),
        Email.updated_at,"Email","Communication updated","Recorded")
    add(select(VendorEvent.created_at.label("time"),VendorEvent.event).where(VendorEvent.case_id==cid),
        VendorEvent.created_at,"Vendor","Handoff event","Recorded")
    add(select(VendorReport.created_at.label("time")).where(VendorReport.case_id==cid),
        VendorReport.created_at,"Vendor","Report uploaded","Stored")
    events.sort(key=lambda r:r["time"] or "",reverse=True)
    return {"events":events[:MAX_EVENTS],"limit":MAX_EVENTS,"case_id":cid}

@router.get("/export")
def export(format: str=Query("xlsx",pattern="^(xlsx|pdf)$"),confirm: bool=False,f: dict=Depends(filters),db: Session=Depends(get_db)):
    if not confirm:
        raise HTTPException(400,"Confirm fictional report export.")
    read_only(db)
    report=snapshot(db,f)
    if format=="pdf":
        content=pdf_bytes(report); mime="application/pdf"
    else:
        content=excel_bytes(report); mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(content,media_type=mime,headers={"Content-Disposition":f'attachment; filename="BGV_Monitoring.{format}"',
                                                    "Cache-Control":"no-store"})
