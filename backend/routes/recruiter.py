from backend.utils.company_policy_service import case_metadata
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from backend.database import get_db
from backend.models.bgv_case import BGVCaseCreate
from backend.models.db_models import VerificationCase
from backend.utils.checklist import (
    generate_verification_checklist, generate_document_checklist
)
from backend.routes.candidate import issue_link, submission_summary

router = APIRouter(prefix="/recruiter", tags=["Recruiter"])


def serialize_case(case, db):
    return {**{column.name: getattr(case, column.name)
            for column in case.__table__.columns}, **case_metadata(db, case)}


@router.post("/create-case", status_code=201)
def create_bgv_case(candidate: BGVCaseCreate, db: Session = Depends(get_db)):
    case = VerificationCase(
        case_id=f"PWC-BGV-{uuid4().hex.upper()}",
        **candidate.model_dump(mode="json"),
        verification_checklist=generate_verification_checklist(candidate.bgv_type),
        document_checklist=generate_document_checklist(candidate.bgv_type),
        document_status="Pending",
        vendor_status="Not Started",
        signed_report_status="Pending",
        overall_status="Documents Pending"
    )
    try:
        db.add(case)
        db.flush()
        invitation = issue_link(db, case.case_id)
        db.commit()
        db.refresh(case)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(500, "Unable to save BGV case.")
    return {
        "message": "BGV case created successfully",
        "case": serialize_case(case, db),
        **invitation
    }


@router.get("/cases")
def get_all_cases(db: Session = Depends(get_db)):
    cases = db.scalars(select(VerificationCase).order_by(
        VerificationCase.created_at.desc()
    )).all()
    return {"total_cases": len(cases),
            "cases": [serialize_case(case, db) for case in cases]}


@router.get("/cases/{case_id}")
def get_case(case_id: str, db: Session = Depends(get_db)):
    case = db.get(VerificationCase, case_id)
    if case is None:
        raise HTTPException(404, "BGV case not found.")
    return {**serialize_case(case, db), "candidate_submission": submission_summary(db, case)}


@router.post("/cases/{case_id}/candidate-link")
def regenerate_candidate_link(case_id: str, db: Session = Depends(get_db)):
    case = db.scalar(select(VerificationCase).where(
        VerificationCase.case_id == case_id
    ).with_for_update())
    if case is None:
        raise HTTPException(404, "BGV case not found.")
    try:
        invitation = issue_link(db, case_id)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(500, "Unable to generate candidate link.")
    return invitation
# PHASE12_INTEGRATION
