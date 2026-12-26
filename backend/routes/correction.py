from backend.utils.discrepancy_policy import document_discrepancy
from backend.utils.discrepancy_service import history_comparison
from backend.utils import form_revision_service as fr
from backend.utils import role_email_service as roles
from fastapi import APIRouter, Depends, HTTPException, Request, Header, Form, File, UploadFile
from pydantic import BaseModel,Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models.db_models import VerificationCase
from backend.models.closure import ClosureCase
from backend.models.correction import DocumentCorrection
from backend.models.candidate_models import CandidateDocument
from backend.models.document_review import DocumentReview
from backend.models.vendor_handoff import VendorHandoff,now
from backend.routes import vendor
from backend.utils import correction_service as service
from backend.utils import closure_service as cl
from backend.utils.correction_policy import classification_state
from backend.utils.security_policy import bearer
from backend.utils.candidate_security import MAX_BYTES

router=APIRouter(tags=["Phase 11 document corrections — synthetic test only"])

class CorrectionRequest(BaseModel):
    synthetic_only:bool=False
    human_reviewed:bool=False
    document_id:str | None=Field(default=None,max_length=36)
    form_field:str | None=Field(default=None,max_length=40)
    form_digest:str | None=Field(default=None,min_length=64,max_length=64)
    fingerprint:str=Field(min_length=64,max_length=64)
    reason:str=Field(min_length=1,max_length=500)
    review_digest:str | None=Field(default=None,min_length=64,max_length=64)

@router.get("/corrections/cases/{cid}")
def status(cid:str,db:Session=Depends(get_db)):
    case=db.get(VerificationCase,cid)
    if not case:raise HTTPException(404,"Case not found.")
    row=db.get(ClosureCase,cid)
    h=db.get(VendorHandoff,cid)
    current=False
    if h:
        try:vendor.fresh(db,case,h,h.fingerprint);current=True
        except HTTPException:pass
    # Only project metadata and summaries; neither original nor replacement binary is exposed.
    docs=db.execute(select(CandidateDocument.document_id,CandidateDocument.document_type,
        CandidateDocument.filename,DocumentReview.result).outerjoin(DocumentReview,
            CandidateDocument.document_id==DocumentReview.document_id)
        .where(CandidateDocument.case_id==cid).order_by(CandidateDocument.document_type)).all()
    current_results={d.document_id:d.result for d in docs}
    items={i["id"]:i for i in row.items} if row else {}
    documents=[]
    for d in docs:
        result=d.result or {}
        item=items.get("doc:"+d.document_id,{})
        documents.append({"document_id":d.document_id,"type":d.document_type,"filename":d.filename,
            "suggested":result.get("suggested_type","Unknown"),
            "category":classification_state(result.get("suggested_type"),result.get("type_observation")=="Different label",d.document_type),
            "vendor_state":item.get("state","Pending"),"vendor_comment":item.get("comment",""),
            "discrepancy":document_discrepancy(result,d.document_type)})
    if not row:
        return {"enabled":False,"case_id":cid,"documents":documents}
    history=[]
    for r in db.scalars(select(DocumentCorrection).where(DocumentCorrection.case_id==cid)
                         .order_by(DocumentCorrection.created_at.desc())):
        m=service.mail_row(db,r)
        history.append({"request_id":r.request_id,"state":r.state,"document_type":r.document_type,
            "original_filename":r.original_filename,"original_sha256":r.original_sha256,
            "replacement_filename":r.replacement_filename,"replacement_sha256":r.replacement_sha256,
            "reason":r.reason,"requested_by":r.requested_by,"created_at":r.created_at,"replaced_at":r.replaced_at,
            "expires_at":r.expires_at,"expired":r.expires_at<=now(),
            "email_status":m.status if m else "Not sent",
            "revision_grant":r.prior_snapshot.get("grant_id"),
            "comparison":None if fr.is_form(r) else history_comparison(r,current_results),
            "form_revision":fr.history(r) if fr.is_form(r) else None})
    active=any(r["state"]=="Requested" for r in history)
    eligible=(not row.closed_at and not row.revoked and not row.signed_report_id
              and not cl.mail_row(db,row,cl.SIGNED) and not active and current
              and bool(h and (h.stage in ("Prepared","Approved") or (row.grant_id and h.stage=="Handoff recorded")))
              and cl.eligible(db,row))
    to,cc=roles.display_correction_inboxes(db,row)
    return {"enabled":True,"case_id":cid,"case_status":case.overall_status,
            "active":active,"closed":bool(row.closed_at),"current":current,
            "can_request":bool(eligible),"automation_ready":cl.eligible(db,row),
            "fingerprint":h.fingerprint if h else None,"test_to":to,"test_cc":cc,
            "documents":documents,"history":history,"form_revision":fr.option_data(db,cid)}

@router.post("/corrections/cases/{cid}/request")
def request(cid:str,req:CorrectionRequest,http_request:Request,db:Session=Depends(get_db)):
    if not req.synthetic_only or not req.human_reviewed:
        raise HTTPException(400,"Confirm fictional test and human-reviewed correction.")
    if req.form_field is not None:
        if req.document_id is not None or not req.form_digest:
            raise HTTPException(400,"Select exactly one form field revision.")
        rid=fr.request_form(db,cid,req.form_field,req.fingerprint,req.form_digest,req.reason,http_request.state.staff["username"])
        return {"request_id":rid,"message":"Form correction authorized; agent will send test email."}
    if not req.document_id or req.form_digest is not None:
        raise HTTPException(400,"Select one document.")
    rid=service.request_correction(db,cid,req.document_id,req.fingerprint,req.reason,
                                   http_request.state.staff["username"],review_digest_expected=req.review_digest)
    return {"request_id":rid,"message":"Correction authorized; prior vendor access revoked. Agent will send test email."}

@router.get("/correction-portal/session")
def session(authorization:str=Header(default=""),db:Session=Depends(get_db)):
    case,row,r=service.authenticate(db,bearer(authorization))
    extra=fr.portal_data(db,case,r) if fr.is_form(r) else {"kind":"document"}
    return {**extra,"case_id":case.case_id,"document_type":r.document_type,"original_filename":r.original_filename,
            "reason":r.reason,"expires_at":r.expires_at}

@router.post("/correction-portal/replacement",status_code=201)
def replacement(file:UploadFile | None=File(None),synthetic_only:bool=Form(False),
                form_value:str | None=Form(None),
                authorization:str=Header(default=""),db:Session=Depends(get_db)):
    try:
        if not synthetic_only:raise HTTPException(400,"Confirm fictional test data only.")
        case,row,r=service.authenticate(db,bearer(authorization))
        if fr.is_form(r):
            if file is not None or form_value is None:
                raise HTTPException(400,"Submit only the authorized fictional form value.")
            fr.submit_form(db,case,row,r,form_value)
            return {"message":"Form revision received. Private link closed; agent will reanalyse."}
        if file is None or form_value is not None:
            raise HTTPException(400,"Submit only a replacement file.")
        new=service.replace_document(db,case,row,r,file.filename,file.file.read(MAX_BYTES+1))
        return {"document_id":new,"message":"Replacement received. This private link is now closed. Agent will reanalyse."}
    finally:
        if file is not None:file.file.close()
# PHASE16_INTEGRATION
# PHASE17_INTEGRATION
# PHASE18_INTEGRATION
