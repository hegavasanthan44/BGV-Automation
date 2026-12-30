"""Staff-only private HR review journal and explicit original-file inspection."""
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models.db_models import VerificationCase
from backend.models.candidate_models import CandidateSubmission, CandidateDocument
from backend.models.document_review import DocumentReview
from backend.models.hr_comparison import HRComparisonReview as HR
from backend.models.vendor_handoff import VendorHandoff
from backend.models.closure import ClosureCase
from backend.utils import hr_comparison_policy as p

router=APIRouter(prefix="/review",tags=["HR comparison review"])

class RecordRequest(BaseModel):
    evidence_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    prior_event_id: str | None = Field(default=None,max_length=36)
    field: str = Field(max_length=40)
    decision: str = Field(max_length=40)
    comment: str = Field(max_length=1000)
    inspected: StrictBool=False

def actor_from(request):
    actor=getattr(request.state,"staff",None)
    if not actor or actor.get("role") not in ("admin","recruiter","reviewer"):
        raise HTTPException(403,"Authorized staff required.")
    return actor

def load_context(db,cid,did,lock=False):
    q=select(VerificationCase).where(VerificationCase.case_id==cid)
    case=db.scalar(q.with_for_update() if lock else q)
    if not case:raise HTTPException(404,"Case not found.")
    sub=db.get(CandidateSubmission,cid)
    if not sub or not sub.submitted_at:
        raise HTTPException(409,"Finalized candidate submission required.")
    # Select metadata only. Binary content is read exclusively by the original-file endpoint.
    q=select(CandidateDocument.document_id,CandidateDocument.sha256,
             CandidateDocument.filename,CandidateDocument.extension,CandidateDocument.size_bytes).where(
             CandidateDocument.document_id==did,CandidateDocument.case_id==cid)
    doc=db.execute(q.with_for_update() if lock else q).mappings().first()
    if not doc:raise HTTPException(404,"Document not found in this case.")
    review=db.get(DocumentReview,did)
    if review and review.case_id!=cid:
        raise HTTPException(409,"Review does not belong to this document case.")
    return case,sub,doc,review

def ensure_open(db,case):
    from backend.utils.closure_service import freeze_guard
    freeze_guard(db,case.case_id)
    closure=db.get(ClosureCase,case.case_id)
    if closure and closure.closed_at:
        raise HTTPException(409,"Case closure is recorded; HR review is read-only.")
    handoff=db.get(VendorHandoff,case.case_id)
    if handoff and handoff.stage in ("Approved","Handoff recorded","Response received"):
        raise HTTPException(409,"Vendor sharing has been approved or recorded; HR review is read-only.")

def evidence(cid,did,sub,doc,review):
    if not review:return None
    return p.evidence_key(cid,did,doc["sha256"],sub.form_data,review.result,review.reviewed_at)

def serialize(event,key):
    return {"event_id":event.event_id,"field":event.field,"decision":event.decision,
            "decision_label":p.DECISIONS.get(event.decision,event.decision),
            "outcome":event.outcome,"comment":event.comment,
            "reviewer":event.reviewer_name,"created_at":event.created_at,
            "evidence_current":event.evidence_key==key}

def latest_for(db,cid,did,key,field):
    return db.scalar(select(HR).where(HR.case_id==cid,HR.document_id==did,
       HR.evidence_key==key,HR.field==field).order_by(HR.created_at.desc(),HR.event_id.desc()).limit(1))

def state_view(db,cid,did,case,sub,doc,review):
    key=evidence(cid,did,sub,doc,review)
    choices=p.supported_fields(review.result,sub.form_data) if review else []
    can_record=True; reason=None
    try:ensure_open(db,case)
    except HTTPException as exc:
        can_record=False;reason=exc.detail
    current=[]
    for opt in choices:
        last=latest_for(db,cid,did,key,opt["field"])
        opt["prior_event_id"]=last.event_id if last else None
        if last:current.append(serialize(last,key))
    history=list(db.scalars(select(HR).where(HR.case_id==cid,HR.document_id==did)
                 .order_by(HR.created_at.desc(),HR.event_id.desc()).limit(50)))
    return {"evidence_key":key,"fields":choices,"current_reviews":current,
            "history":[serialize(e,key) for e in history],
            "can_record":can_record,"read_only_reason":reason,
            "original_available":doc["extension"].lower() in (".pdf",".png",".jpg",".jpeg")
                                   and 0<doc["size_bytes"]<=10*1024*1024}

@router.get("/cases/{cid}/documents/{did}/hr-comparison")
def get_comparison(cid:str,did:str,request:Request,db:Session=Depends(get_db)):
    actor_from(request)
    return state_view(db,cid,did,*load_context(db,cid,did))

@router.post("/cases/{cid}/documents/{did}/hr-comparison")
def record_comparison(cid:str,did:str,body:RecordRequest,request:Request,db:Session=Depends(get_db)):
    actor=actor_from(request)
    if body.inspected is not True:
        raise HTTPException(400,"Confirm that you inspected the original and saved reference.")
    case,sub,doc,review=load_context(db,cid,did,lock=True)
    ensure_open(db,case)
    key=evidence(cid,did,sub,doc,review)
    if not key or key!=body.evidence_key:
        raise HTTPException(409,"The document, saved form or AI analysis changed. Refresh before reviewing.")
    opts={opt["field"]:opt for opt in p.supported_fields(review.result,sub.form_data)}
    option=opts.get(body.field)
    if not option:raise HTTPException(409,"This field is not eligible for the HR interpretation controls.")
    try:
        outcome=p.interpret(option,body.decision);comment=p.clean_comment(body.comment)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from None
    last=latest_for(db,cid,did,key,body.field)
    # An exact repeat from the same actor does not create a duplicate event.
    if last and last.decision==body.decision and last.comment==comment and last.reviewer_id==actor["staff_id"]:
        return {"review":serialize(last,key),"message":"Identical HR observation already saved."}
    if (last.event_id if last else None)!=body.prior_event_id:
        raise HTTPException(409,"Another HR observation was recorded. Reload before adding a new one.")
    event=HR(event_id=str(uuid4()),case_id=cid,document_id=did,evidence_key=key,field=body.field,
             decision=body.decision,outcome=outcome,comment=comment,
             reviewer_id=actor["staff_id"],reviewer_name=actor["username"],
             created_at=datetime.now(timezone.utc))
    db.add(event);db.commit()
    return {"review":serialize(event,key),"message":"HR observation saved. AI review and verification status unchanged."}

@router.get("/cases/{cid}/documents/{did}/original")
def download_original(cid:str,did:str,request:Request,db:Session=Depends(get_db)):
    actor_from(request)
    case,sub,doc,review=load_context(db,cid,did)
    ext=doc["extension"].lower()
    if ext not in (".pdf",".png",".jpg",".jpeg") or not 0<doc["size_bytes"]<=10*1024*1024:
        raise HTTPException(409,"Original-file inspection is unavailable for this format or size.")
    raw=db.scalar(select(CandidateDocument.content).where(
        CandidateDocument.case_id==cid,CandidateDocument.document_id==did))
    if not raw or len(raw)!=doc["size_bytes"]:
        raise HTTPException(409,"Stored document changed or is unavailable.")
    import hashlib
    if hashlib.sha256(bytes(raw)).hexdigest()!=doc["sha256"]:
        raise HTTPException(409,"Stored document checksum changed. Inspect the source.")
    # Explicit authenticated download, never a public or vendor link.
    return Response(bytes(raw),media_type="application/octet-stream",
                    headers={"Content-Disposition":"attachment; filename=original"+ext,
                             "Cache-Control":"no-store"})
