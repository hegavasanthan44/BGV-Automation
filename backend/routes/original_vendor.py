"""Staff-managed original sharing. The existing private vendor portal checks both secrets."""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models.db_models import VerificationCase
from backend.models.closure import ClosureCase
from backend.models.original_vendor import OriginalVendorGrant
from backend.models.vendor_handoff import VendorHandoff, VendorReport, now
from backend.utils import original_vendor_service as ov, original_vendor_policy as op
from backend.utils import closure_service as cl
from backend.utils.closure_policy import all_passed
from backend.routes import vendor, closure
from backend.utils.vendor_handoff import safe_name

router=APIRouter(prefix="/original-vendor/cases",tags=["Authorized original vendor handoff"])

class Approve(BaseModel):
    fingerprint: str = Field(min_length=64,max_length=64)
    recipient: str = Field(max_length=254)
    authority_reference: str = Field(min_length=5,max_length=200)
    review_note: str = Field(min_length=5,max_length=500)
    exact_package_reviewed: StrictBool = False
    authorized_sharing: StrictBool = False

class Revoke(BaseModel):
    confirm_revoke: StrictBool = False

class Close(BaseModel):
    inspected_exact_report: StrictBool = False
    report_id: str = Field(max_length=36)
    sha256: str = Field(min_length=64,max_length=64)

def case_for(db,cid):
    case=db.get(VerificationCase,cid)
    if not case:raise HTTPException(404,"Case not found.")
    ov.require_original(db,cid)
    return case

@router.get("/{cid}")
def status(cid:str,db:Session=Depends(get_db)):
    case=case_for(db,cid)
    row=db.get(ClosureCase,cid);grant=db.get(OriginalVendorGrant,cid);h=db.get(VendorHandoff,cid)
    current=False;blocker=None;manifest=None
    try:
        manifest=ov.current_manifest(db,case)
        if h:
            ov.fresh(db,case,h,h.fingerprint);current=True
    except HTTPException as exc:
        blocker=exc.detail
    if not grant and ov.blocked_prior(db,cid):
        blocker="Earlier vendor sharing or revocation exists; preserved without conversion."
    target=op.configured_recipient(case.vendor_name,case.vendor_email)
    items=(row.items or []) if grant and row else []
    def mail(event):
        m=cl.mail_row(db,row,event) if grant and row else None
        return m.status if m else None
    return {"case_id":cid,"vendor":case.vendor_name,"registered_recipient":case.vendor_email,
        "configured_recipient":target,"stage":h.stage if h else "Not prepared",
        "manifest":h.manifest if h and h.manifest.get("sharing_mode")==op.MODE else None,
        "fingerprint":h.fingerprint if current and h else None,"current":current,"blocker":blocker,
        "can_prepare":bool(manifest and not ov.blocked_prior(db,cid)),
        "grant":bool(grant),"approved_to":grant.recipient if grant else None,
        "approved_by":grant.approved_by if grant else None,"approved_at":grant.approved_at if grant else None,
        "authority_reference":grant.authority_reference if grant else None,
        "review_note":grant.review_note if grant else None,
        "expires_at":row.expires_at if grant and row else None,
        "expired":bool(grant and row and row.expires_at and row.expires_at<=now()),
        "revoked":bool(grant and row and row.revoked),"closed":bool(grant and row and row.closed_at),
        "closed_by":row.closed_by if grant and row else None,
        "automation_ready":bool(grant and row and ov.ready(db,row)), "items":items,
        "all_passed":all_passed(items),"invite_status":mail(cl.INVITE),"signed_status":mail(cl.SIGNED),
        "report":closure.report_meta(db,row) if grant and row else None}

@router.post("/{cid}/prepare")
def prepare(cid:str,db:Session=Depends(get_db)):
    case_for(db,cid)
    ov.prepare(db,cid)
    return {"message":"Current package prepared locally; no external sharing."}

@router.post("/{cid}/approve")
def approve(cid:str,req:Approve,request:Request,db:Session=Depends(get_db)):
    if not req.exact_package_reviewed or not req.authorized_sharing:
        raise HTTPException(400,"Explicit HR package review and authorization required.")
    case=cl.lock_case(db,cid)
    ov.approve(db,case,req.fingerprint,req.recipient,req.authority_reference,req.review_note,
               str(request.state.staff["username"])[:64])
    return {"message":"Sharing authorized. Worker will send the invitation when ready."}

@router.get("/{cid}/access-code")
def access_code(cid:str,db:Session=Depends(get_db)):
    case=cl.lock_case(db,cid)
    return {"code":ov.code_for(db,case,db.get(ClosureCase,cid))}

@router.post("/{cid}/revoke")
def revoke(cid:str,req:Revoke,db:Session=Depends(get_db)):
    if not req.confirm_revoke:raise HTTPException(400,"Explicit revocation required.")
    case_for(db,cid)
    # Revocation must still work if the collection policy is disabled.
    from sqlalchemy import select
    db.scalar(select(VerificationCase).where(VerificationCase.case_id==cid).with_for_update())
    row=db.get(ClosureCase,cid);grant=db.get(OriginalVendorGrant,cid)
    if not grant or not row or row.closed_at or row.grant_id!=grant.grant_id:
        raise HTTPException(409,"No active original grant to revoke.")
    if not row.revoked:
        row.revoked=True;row.updated_at=now()
        vendor.event(db,vendor.get_row(db,cid),"Original vendor access revoked")
        db.commit()
    return {"message":"Revoked. Prior downloads cannot be recalled; evidence retained."}

@router.get("/{cid}/report")
def report(cid:str,db:Session=Depends(get_db)):
    case_for(db,cid)
    row=db.get(ClosureCase,cid);g=db.get(OriginalVendorGrant,cid)
    if not g or not row or g.grant_id!=row.grant_id:
        raise HTTPException(404,"Original vendor report not found.")
    meta=closure.report_meta(db,row)
    if not meta:raise HTTPException(404,"Report not received.")
    pdf=db.get(VendorReport,meta["id"])
    try:sha=ov.validate_original_report(bytes(pdf.content))
    except ValueError:raise HTTPException(409,"Stored PDF unreadable.") from None
    if sha!=meta["sha256"]:raise HTTPException(409,"Stored report changed.")
    return Response(bytes(pdf.content),media_type="application/pdf",headers={
        "Cache-Control":"no-store","Content-Disposition":'attachment; filename="'+safe_name(pdf.filename)+'"'})

@router.post("/{cid}/close")
def close(cid:str,req:Close,request:Request,db:Session=Depends(get_db)):
    if not req.inspected_exact_report:raise HTTPException(400,"Approve the inspected signed report explicitly.")
    case=cl.lock_case(db,cid);row=db.get(ClosureCase,cid)
    ov.bound_grant(db,case,row)
    if row.revoked or row.closed_at:raise HTTPException(409,"Grant is inactive or closed.")
    h=ov.fresh(db,case,vendor.get_row(db,cid),row.fingerprint)
    meta=closure.report_meta(db,row)
    if not (h.stage=="Response received" and all_passed(row.items) and cl.accepted(db,row,cl.INVITE)
            and cl.accepted(db,row,cl.SIGNED) and meta and meta["id"]==req.report_id and meta["sha256"]==req.sha256):
        raise HTTPException(409,"Current completed vendor checks and exact signed report required.")
    try:sha=ov.validate_original_report(bytes(db.get(VendorReport,req.report_id).content))
    except ValueError:raise HTTPException(409,"Stored PDF unreadable.") from None
    if sha!=req.sha256:raise HTTPException(409,"Report changed.")
    row.closed_at=now();row.updated_at=now();row.closed_by=str(request.state.staff["username"])[:64]
    case.vendor_status="Completed";case.signed_report_status="Received";case.overall_status="Completed"
    vendor.event(db,h,"Original vendor report inspected; BGV closed",{"report_id":req.report_id,"sha256":sha})
    db.commit()
    return {"message":"Background verification record closed by HR. No automated employment decision."}
