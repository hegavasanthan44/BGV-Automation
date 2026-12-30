from backend.utils.discrepancy_service import capture_replacement_review
from backend.utils import gemini_original_policy as original_ai
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StrictBool
from typing import Literal
from backend.utils.review_pipeline import process_review
from backend.utils.visual_document import enabled, synthetic_ready
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models.db_models import VerificationCase
from backend.models.candidate_models import CandidateSubmission, CandidateDocument
from backend.models.document_review import DocumentReview
from backend.utils.candidate_security import allowed_documents

router = APIRouter(prefix="/review", tags=["Document review - localhost prototype"])

class ReviewRequest(BaseModel):
    use_gemini: bool = False
    synthetic_only: bool = False
    original_pilot: bool = False
    analysis_engine: Literal["legacy","visual","local"] = "legacy"
    visual_confirmed: StrictBool = False

def require_submission(db, case_id):
    case = db.get(VerificationCase, case_id)
    form = db.get(CandidateSubmission, case_id)
    if not case:
        raise HTTPException(404, "Case not found.")
    if not form or not form.submitted_at:
        raise HTTPException(409, "Candidate must submit the case before review.")
    return case, form

@router.get("/cases/{case_id}")
def review_results(case_id: str, db: Session = Depends(get_db)):
    case, form = require_submission(db, case_id)
    docs = db.execute(select(CandidateDocument.document_id, CandidateDocument.filename,
                             CandidateDocument.document_type).where(CandidateDocument.case_id == case_id)).mappings()
    results = {r.document_id: r for r in db.scalars(select(DocumentReview).where(DocumentReview.case_id == case_id))}
    return {"visual_requirements":original_ai.visual_requirements(case_id,form.form_data), "visual_synthetic_enabled":synthetic_ready(case_id,form.form_data), "visual_original_enabled":enabled(case_id,form.form_data,True), "original_pilot": original_ai.original_case(case_id,form.form_data), "gemini_original_enabled":original_ai.approved(case_id,form.form_data), "gemini_limit":original_ai.limit(case_id,form.form_data), "documents": [{**dict(d),
        "result": results[d["document_id"]].result if d["document_id"] in results else None,
        "reviewed_at": results[d["document_id"]].reviewed_at if d["document_id"] in results else None} for d in docs]}

@router.post("/cases/{case_id}/documents/{document_id}")
def run_review(case_id: str, document_id: str, request: ReviewRequest, db: Session = Depends(get_db)):
    if not request.synthetic_only and not request.original_pilot:
        raise HTTPException(400, "Confirm the applicable document review mode.")
    db.scalar(select(VerificationCase).where(VerificationCase.case_id == case_id).with_for_update())
    from backend.utils.closure_service import freeze_guard
    freeze_guard(db, case_id)
    case, form = require_submission(db, case_id)
    pilot=original_ai.original_case(case_id,form.form_data)
    if request.original_pilot != pilot:
        raise HTTPException(409,"Reload and confirm the current document review mode.")
    doc = db.scalar(select(CandidateDocument).where(CandidateDocument.case_id == case_id,
                        CandidateDocument.document_id == document_id).with_for_update())
    if not doc:
        raise HTTPException(404, "Document not found in this case.")
    result = process_review(bytes(doc.content), doc.extension, doc.document_type,
                            allowed_documents(case.document_checklist), form.form_data, case_id,
                            use_gemini=request.use_gemini, engine=request.analysis_engine,
                            pilot=pilot, visual_confirmed=request.visual_confirmed)
    row = db.get(DocumentReview, document_id)
    if not row:
        row = DocumentReview(document_id=document_id, case_id=case_id)
        db.add(row)
    row.result = result
    row.reviewed_at = datetime.now(timezone.utc)
    capture_replacement_review(db,case_id,doc,result,row.reviewed_at,"Individual review")
    db.commit()
    return result
# PHASE10_INTEGRATION
# PHASE14_INTEGRATION
# PHASE15_INTEGRATION
# PHASE16_INTEGRATION
# PHASE17_INTEGRATION
