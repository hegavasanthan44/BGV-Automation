"""Phase 10: staff-controlled sharing and closure, case-scoped vendor bearer access."""
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form, Header
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from uuid import uuid4
from backend.database import get_db
from backend.models.closure import ClosureCase, ClosureEmailCC
from backend.models.db_models import VerificationCase
from backend.models.vendor_handoff import VendorHandoff, VendorReport, now
from backend.models.candidate_models import CandidateDocument
from backend.models.agent import AgentEnrollment, AgentControl
from backend.models.email_log import EmailLog
from backend.routes import vendor
from backend.utils.closure_service import (lock_case,row_for,fresh,new_grant,access,
    accepted,mail_row,eligible,INVITE,SIGNED)
from backend.utils.closure_policy import all_passed,updated_items
from backend.utils.closure_cc import configured_inboxes
from backend.utils import role_email_service as roles
from backend.utils.correction_guard import active_correction
from backend.utils.security_policy import bearer
from backend.utils.vendor_handoff import package, validate_report,safe_name,MAX_REPORT_BYTES
from backend.utils.gmail_service import sending_enabled,token_path
from backend.utils import original_vendor_service as ov, original_vendor_policy as op
from backend.models.original_vendor import OriginalVendorGrant

router=APIRouter(tags=["Phase 10 fictional vendor closure"])

class Confirm(BaseModel):
    synthetic_only: bool=False
class Enable(Confirm):
    owns_both_inboxes: bool=False
    test_to: str
    test_cc: str
class Approve(Confirm):
    human_reviewed: bool=False
    fingerprint: str
class ItemUpdate(Confirm):
    original_authorized: bool=False
    item_id: str=Field(max_length=200)
    state: str
    comment: str=Field(default="",max_length=500)
class Close(Confirm):
    inspected_signed_pdf: bool=False
    report_id: str
    sha256: str

def confirm(value):
    if not value:
        raise HTTPException(400,"Explicit fictional test confirmation required.")

def config(db,cid):
    try: to,cc=roles.vendor_inboxes(db,cid)
    except ValueError: to,cc=None,None
    return {"test_to":to,"test_cc":cc,"gmail_enabled":sending_enabled(),"oauth_found":token_path().is_file()}

def report_meta(db,row):
    if not row.signed_report_id:return None
    q=db.get(VendorReport,row.signed_report_id)
    return {"id":q.report_id,"filename":q.filename,"sha256":q.sha256,"created_at":q.created_at} if q and q.case_id==row.case_id else None

def public_view(db,row):
    return {"case_id":row.case_id,"expires_at":row.expires_at,"items":row.items,
            "all_passed":all_passed(row.items),"signed_requested":accepted(db,row,SIGNED),
            "report":report_meta(db,row)}

@router.get("/closure/cases/{cid}")
def status(cid:str,db:Session=Depends(get_db)):
    case=db.get(VerificationCase,cid)
    if not case:raise HTTPException(404,"Case not found.")
    original=ov.is_original_case(db,cid)
    if original:return {"original_vendor_mode":True,"case_id":cid}
    row=db.get(ClosureCase,cid)
    h=db.get(VendorHandoff,cid)
    package_current=False
    if h:
        try:vendor.fresh(db,case,h,h.fingerprint);package_current=True
        except HTTPException:pass
    data={"config":config(db,cid),"routing":roles.safe_status(db,cid),"enabled":bool(row),"case_id":cid,"overall_status":case.overall_status,
          "correction_pending":bool(active_correction(db,cid)),"package_current":package_current,
          "handoff_stage":h.stage if h else None,"fingerprint":h.fingerprint if h else None,
          "manifest":h.manifest if h else None}
    if not row:return data
    current=False
    if row.grant_id:
        try:fresh(db,case,row);current=True
        except HTTPException:pass
    messages=db.execute(select(EmailLog.event,EmailLog.status,EmailLog.recipient,ClosureEmailCC.cc,
        EmailLog.gmail_message_id,EmailLog.created_at).outerjoin(ClosureEmailCC,ClosureEmailCC.email_id==EmailLog.email_id)
        .where(EmailLog.case_id==cid).order_by(EmailLog.created_at.desc())).mappings()
    return {**data,**public_view(db,row),"grant":bool(row.grant_id),"revoked":row.revoked,
            "closed_at":row.closed_at,"closed_by":row.closed_by,"fresh":current,
            "approved_to":row.test_to,"approved_cc":row.test_cc,"automation_ready":eligible(db,row),
            "invite_status":((m.status) if (m:=mail_row(db,row,INVITE)) else None),
            "request_status":((m.status) if (m:=mail_row(db,row,SIGNED)) else None),
            "expired":bool(row.expires_at and row.expires_at<=now()),
            "emails":[dict(r) for r in messages]}

@router.post("/closure/cases/{cid}/enable")
def enable(cid:str,req:Enable,db:Session=Depends(get_db)):
    confirm(req.synthetic_only and req.owns_both_inboxes)
    lock_case(db,cid)
    ov.deny_original(db,cid)
    if db.get(ClosureCase,cid):raise HTTPException(409,"Already configured; no replacement of recipients.")
    h=db.get(VendorHandoff,cid)
    if h and h.stage in ("Handoff recorded","Response received"):
        raise HTTPException(409,"Existing manual handoff is preserved; create a fresh case for Phase 10.")
    try: to,cc=roles.vendor_inboxes(db,cid)
    except ValueError as exc:raise HTTPException(409,str(exc))
    if (req.test_to,req.test_cc)!=(to,cc):
        raise HTTPException(409,"Test inbox configuration changed; reload and reconfirm.")
    db.add(ClosureCase(case_id=cid,test_to=to,test_cc=cc,items=[]))
    db.commit()
    return {"message":"Phase 10 enabled. Enroll case in Autonomous BGV Agent before sharing."}

@router.post("/closure/cases/{cid}/approve")
def approve(cid:str,req:Approve,db:Session=Depends(get_db)):
    confirm(req.synthetic_only and req.human_reviewed)
    case=lock_case(db,cid)
    ov.deny_original(db,cid)
    new_grant(db,case,row_for(db,cid),req.fingerprint)
    return {"message":"Sharing approved. Worker will send the test invitation automatically."}

@router.post("/closure/cases/{cid}/revoke")
def revoke(cid:str,req:Confirm,db:Session=Depends(get_db)):
    confirm(req.synthetic_only)
    lock_case(db,cid)
    ov.deny_original(db,cid)
    row=row_for(db,cid)
    if row.closed_at:raise HTTPException(409,"Closed records are immutable.")
    row.revoked=True;row.updated_at=now()
    h=db.get(VendorHandoff,cid)
    if h:vendor.event(db,h,"Phase 10 test access revoked")
    db.commit()
    return {"message":"Test sharing revoked. Use a new fictional case; existing evidence retained."}

@router.get("/vendor-portal/session")
def session(authorization:str=Header(default=""),db:Session=Depends(get_db),code:str=Header(default="",alias="X-BGV-Vendor-Code")):
    _,row,h=access(db,bearer(authorization),code)
    result=public_view(db,row)
    if h.manifest.get("sharing_mode")==op.MODE:
        result["original_vendor_mode"]=True
        result["reference_form"]=h.manifest["reference_form"]
    if "fictional_candidate_form" in h.manifest:
        result["fictional_candidate_form"]=h.manifest["fictional_candidate_form"]
    return result

@router.get("/vendor-portal/package")
def download(authorization:str=Header(default=""),db:Session=Depends(get_db),code:str=Header(default="",alias="X-BGV-Vendor-Code")):
    case,row,h=access(db,bearer(authorization),code)
    original=h.manifest.get("sharing_mode")==op.MODE
    def read_doc(doc_id):
        data=db.scalar(select(CandidateDocument.content).where(CandidateDocument.case_id==case.case_id,
                   CandidateDocument.document_id==doc_id))
        if data is None:raise ValueError("Document unavailable.")
        return bytes(data)
    try:content=(op.package if original else package)(h.manifest,read_doc)
    except ValueError as exc:raise HTTPException(409,str(exc))
    vendor.event(db,h,"Authorized original package downloaded" if original else "Phase 10 test package downloaded")
    db.commit()
    return Response(content,media_type="application/zip",headers={"Content-Disposition":
        "attachment; filename="+safe_name(case.case_id)+("_BGV.zip" if original else "_TEST.zip"),"Cache-Control":"no-store"})

@router.get("/vendor-portal/generated-report")
def generated_report(authorization:str=Header(default=""),db:Session=Depends(get_db),
                     code:str=Header(default="",alias="X-BGV-Vendor-Code")):
    # Reuse the exact case-scoped vendor access, code, expiry, grant and freshness checks.
    # Only the current human result snapshot is rendered; no signature is generated.
    case,row,h=access(db,bearer(authorization),code)
    if row.signed_report_id:
        raise HTTPException(409,"A signed report is already stored; no new unsigned draft is needed.")
    if not all_passed(row.items):
        raise HTTPException(409,"Complete all vendor items and enter their remarks before generating the report.")
    from backend.utils.company_policy_service import case_metadata
    from backend.utils.vendor_report_pdf import report_snapshot,render_pdf
    original=h.manifest.get("sharing_mode")==op.MODE
    try:
        snapshot=report_snapshot(h.manifest,row.items,package_fingerprint=row.fingerprint,
            company=case_metadata(db,case)["company_name"],candidate_name=case.candidate_name,
            generated_at=now(),original=original)
        data=render_pdf(snapshot)
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from None
    if len(data)>MAX_REPORT_BYTES:
        raise HTTPException(409,"Generated report exceeds the allowed PDF size.")
    vendor.event(db,h,"Unsigned original vendor report generated" if original else "Unsigned fictional vendor report generated",
        {"package_fingerprint":snapshot["package_fingerprint"],"result_fingerprint":snapshot["result_fingerprint"]})
    db.commit()
    filename=safe_name(case.case_id)+("_UNSIGNED_BGV.pdf" if original else "_UNSIGNED_TEST_BGV.pdf")
    return Response(data,media_type="application/pdf",headers={
        "Content-Disposition":'attachment; filename="'+filename+'"',"Cache-Control":"no-store",
        "Pragma":"no-cache","X-Content-Type-Options":"nosniff"})

@router.post("/vendor-portal/item")
def item(req:ItemUpdate,authorization:str=Header(default=""),db:Session=Depends(get_db),code:str=Header(default="",alias="X-BGV-Vendor-Code")):
    case,row,h=access(db,bearer(authorization),code)
    original=h.manifest.get("sharing_mode")==op.MODE
    if original:
        if not req.original_authorized or req.synthetic_only:raise HTTPException(400,"Confirm authorized vendor review.")
    else:confirm(req.synthetic_only and not req.original_authorized)
    if row.signed_report_id:raise HTTPException(409,"Results frozen after signed report upload.")
    # Once the signed report has been requested, allow corrections; report upload/closure
    # still require all items passed. No duplicate request is sent after a correction.
    try: row.items=updated_items(row.items,req.item_id,req.state,req.comment)
    except ValueError as exc:raise HTTPException(400,str(exc))
    row.updated_at=now()
    if req.item_id.startswith("check:"):
        name=req.item_id[6:]
        # Legacy tracking is intentionally distinct from vendor verification result.
        h.checks=[{**c,"state":"Response received" if req.state in ("Passed","Failed") else
            ("Needs clarification" if req.state=="Needs clarification" else "Requested"),"note":req.comment}
            if c["check_name"]==name else c for c in h.checks]
        case.verification_checklist=[{**c,"vendor_status":req.state,"vendor_comments":req.comment}
            if c.get("check_name")==name else c for c in case.verification_checklist]
    vendor.event(db,h,"Original vendor result recorded" if original else "Phase 10 vendor item updated",{"item":req.item_id,"state":req.state})
    db.commit()
    return {"message":"Vendor result saved."}

@router.post("/vendor-portal/signed-report",status_code=201)
def upload(synthetic_only:bool=Form(False),signed_attestation:bool=Form(False),file:UploadFile=File(...),
           authorization:str=Header(default=""),db:Session=Depends(get_db),
           code:str=Header(default="",alias="X-BGV-Vendor-Code"),original_authorized:bool=Form(False)):
    case,row,h=access(db,bearer(authorization),code)
    original=h.manifest.get("sharing_mode")==op.MODE
    if original:
        if not original_authorized or synthetic_only or not signed_attestation:raise HTTPException(400,"Confirm authorized signed report submission.")
    else:confirm(synthetic_only and signed_attestation and not original_authorized)
    if row.signed_report_id or not all_passed(row.items) or not accepted(db,row,SIGNED):
        raise HTTPException(409,"All vendor items must pass and the signed-report request must be accepted first; no replacement.")
    data=file.file.read(MAX_REPORT_BYTES+1)
    try:sha=ov.validate_original_report(data) if original else validate_report(data)
    except ValueError as exc:raise HTTPException(400,str(exc))
    if db.scalar(select(VendorReport.report_id).where(VendorReport.case_id==case.case_id,VendorReport.sha256==sha)):
        raise HTTPException(409,"Identical vendor PDF is already stored.")
    rid=str(uuid4())
    db.add(VendorReport(report_id=rid,case_id=case.case_id,filename=safe_name(file.filename or "report.pdf"),
        sha256=sha,size_bytes=len(data),content=data))
    db.flush()
    row.signed_report_id=rid;row.updated_at=now()
    h.stage="Response received"
    case.signed_report_status="Received"
    vendor.event(db,h,"Original signed report received" if original else "Phase 10 signed test PDF received",{"report_id":rid,"sha256":sha})
    db.commit()
    return {"message":"Signed PDF saved. Recruiter signature inspection required." if original else "Fictional signed PDF saved. Recruiter signature inspection required."}

@router.get("/closure/cases/{cid}/report")
def signed_report(cid:str,db:Session=Depends(get_db)):
    ov.deny_original(db,cid)
    row=row_for(db,cid)
    meta=report_meta(db,row)
    if not meta:raise HTTPException(404,"Signed report not found.")
    pdf=db.get(VendorReport,meta["id"])
    return Response(bytes(pdf.content),media_type="application/octet-stream",
        headers={"Content-Disposition":"attachment; filename="+safe_name(pdf.filename),"Cache-Control":"no-store"})

@router.post("/closure/cases/{cid}/close")
def close(cid:str,req:Close,request:Request,db:Session=Depends(get_db)):
    confirm(req.synthetic_only and req.inspected_signed_pdf)
    case=lock_case(db,cid)
    ov.deny_original(db,cid)
    row=row_for(db,cid)
    if not row.grant_id or row.revoked or row.closed_at:
        raise HTTPException(409,"No active unclosed approval.")
    h=fresh(db,case,row)
    meta=report_meta(db,row)
    if not (all_passed(row.items) and accepted(db,row,INVITE) and accepted(db,row,SIGNED)
            and meta and meta["id"]==req.report_id and meta["sha256"]==req.sha256):
        raise HTTPException(409,"Current all-passed checklist and exact signed PDF required.")
    # Verify stored bytes again, not the file name or the vendor's attestation alone.
    try:actual=validate_report(bytes(db.get(VendorReport,req.report_id).content))
    except ValueError:raise HTTPException(409,"Stored PDF invalid.")
    if actual!=req.sha256:raise HTTPException(409,"Stored report changed.")
    row.closed_at=now();row.updated_at=now()
    row.closed_by=str(request.state.staff["username"])[:64]
    case.vendor_status="Completed"
    case.signed_report_status="Received"
    case.overall_status="Completed"
    vendor.event(db,h,"Phase 10 fictional BGV closed",{"report_id":req.report_id,"sha256":req.sha256})
    db.commit()
    return {"message":"BGV completed (fictional test). No employment decision."}
# PHASE11_INTEGRATION
# PHASE13_INTEGRATION
# PHASE18_INTEGRATION
