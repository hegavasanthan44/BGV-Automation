"""Staff-only company case creation. No client-supplied vendor or checklists."""
from copy import deepcopy
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StrictBool
from sqlalchemy import Enum as SAEnum
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models.db_models import VerificationCase
from backend.utils.auto_registration import register_automation, register_original_automation
from backend.utils.original_case_email_policy import enabled as original_email_enabled
from backend.routes.recruiter import serialize_case
from backend.utils.company_policy_service import active_profiles, profile_for_creation, snapshot_row

router = APIRouter(prefix="/company", tags=["Company policy - fictional prototype"])

class CompanyCaseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    profile_id: str = Field(min_length=1, max_length=50)
    candidate_name: str = Field(min_length=2,max_length=150)
    candidate_email: EmailStr
    recruiter_email: EmailStr
    vendor_email: EmailStr
    synthetic_only: bool = False
    authorize_test_email: bool = False
    authorize_original_email: StrictBool = False
    original_email_authority: str = Field(default='', max_length=200)

@router.get("/policies")
def catalog(db: Session = Depends(get_db)):
    return {"profiles": active_profiles(db), "original_email_enabled":original_email_enabled()}

@router.post("/cases", status_code=201)
def create_company_case(req: CompanyCaseCreate, request: Request, db: Session = Depends(get_db)):
    if req.authorize_original_email:
        if req.synthetic_only or req.authorize_test_email:
            raise HTTPException(400, "Choose either authorized original-case routing or fictional test routing.")
        if not original_email_enabled():
            raise HTTPException(409,"Original-case email routing is disabled.")
    elif not req.synthetic_only:
        raise HTTPException(400, "Confirm fictional case details or authorize the original-case contacts.")
    policy = profile_for_creation(db, req.profile_id)
    # Do not attempt an implicit migration if an old database uses an enum without Standard.
    column_type = VerificationCase.__table__.c.bgv_type.type
    if isinstance(column_type, SAEnum) and policy["workflow_type"] not in column_type.enums:
        raise HTTPException(409, "Your legacy BGV column does not support this workflow label. Contact the developer; no case was created.")
    if getattr(column_type,"length",None) and len(policy["workflow_type"]) > column_type.length:
        raise HTTPException(409, "Your legacy BGV column is too short for this workflow label.")
    case = VerificationCase(
        case_id=f"{policy['company_code']}-BGV-{uuid4().hex.upper()}",
        candidate_name=req.candidate_name, candidate_email=str(req.candidate_email),
        recruiter_email=str(req.recruiter_email), vendor_email=str(req.vendor_email),
        vendor_name=policy["vendor_name"], bgv_type=policy["workflow_type"],
        verification_checklist=deepcopy(policy["verification_checklist"]),
        document_checklist=deepcopy(policy["document_checklist"]),
        document_status="Pending", vendor_status="Not Started",
        signed_report_status="Pending", overall_status="Documents Pending")
    try:
        db.add(case)
        db.flush()
        db.add(snapshot_row(case.case_id, policy))
        db.flush()
        if req.authorize_original_email:
            invitation, automation = register_original_automation(db, case, policy, req.original_email_authority,
                                            str(request.state.staff["username"]))
        else:
            invitation, automation = register_automation(db, case, policy, req.authorize_test_email)
        db.flush()
        response = {"message":"BGV case created successfully", "case":serialize_case(case, db), **invitation, "automation": automation}
        db.commit()
        return response
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(500, "Unable to save company case. Check local backend and database schema; no partial case was saved.")
