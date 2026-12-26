"""Local-only, user-triggered LangGraph workflow API for fictional cases."""
from backend.utils.discrepancy_service import capture_replacement_review
from backend.utils.field_comparison import compare_review
from backend.utils.advanced_ocr import extract_document, add_diagnostics
from backend.utils.company_policy_service import require_collection_ready
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from langsmith import tracing_context

from backend.database import get_db
from backend.models.db_models import VerificationCase
from backend.models.candidate_models import CandidateDocument, CandidateSubmission
from backend.models.document_review import DocumentReview
from backend.models.workflow_run import WorkflowRun
from backend.utils.candidate_security import allowed_documents
from backend.utils.document_review import extract_text, analyze_document
from backend.utils.bgv_workflow import build_workflow
from backend.utils.category_classification import current_review

router = APIRouter(prefix="/workflow", tags=["LangGraph workflow - local prototype"])

class WorkflowRequest(BaseModel):
    synthetic_only: bool = False
    gemini_document_ids: list[str] = Field(default_factory=list, max_length=3)

@router.get("/cases/{case_id}/runs")
def runs(case_id: str, db: Session = Depends(get_db)):
    if db.get(VerificationCase, case_id) is None:
        raise HTTPException(404, "Case not found.")
    history = db.scalars(select(WorkflowRun).where(WorkflowRun.case_id == case_id)
              .order_by(WorkflowRun.created_at.desc()).limit(10)).all()
    return {"runs": [{"run_id": row.run_id, "created_at": row.created_at,
                       "status": row.status, "report": row.report} for row in history]}

@router.post("/cases/{case_id}/run", status_code=201)
def run_case(case_id: str, request: WorkflowRequest, db: Session = Depends(get_db)):
    if not request.synthetic_only:
        raise HTTPException(400, "Confirm this case contains fictional test data only.")
    # Lock the case to avoid overlapping case-workflow transactions.
    case = db.scalar(select(VerificationCase).where(VerificationCase.case_id == case_id).with_for_update())
    if case is None:
        raise HTTPException(404, "Case not found.")
    from backend.utils.closure_service import freeze_guard
    freeze_guard(db, case_id)
    require_collection_ready(db, case)
    form = db.get(CandidateSubmission, case_id)
    if form is None or not form.submitted_at:
        raise HTTPException(409, "Candidate submission must be finalized first.")
    checklist = case.document_checklist

    def load_inventory(_case_id):
        docs = db.execute(select(CandidateDocument.document_id, CandidateDocument.document_type,
                    CandidateDocument.filename).where(CandidateDocument.case_id == _case_id)
                    .order_by(CandidateDocument.uploaded_at, CandidateDocument.document_id)).mappings()
        return {"documents": [dict(row) for row in docs],
                "mandatory": checklist.get("mandatory", []),
                "conditional": checklist.get("conditional", [])}

    info = load_inventory(case_id)
    allowed_ids = {doc["document_id"] for doc in info["documents"]}
    selected = set(request.gemini_document_ids)
    if not selected <= allowed_ids:
        raise HTTPException(400, "A selected document does not belong to this case.")

    def process_document(meta, use_gemini):
        # Lock the document using the same rule as the individual review endpoint.
        doc = db.scalar(select(CandidateDocument).where(
            CandidateDocument.document_id == meta["document_id"],
            CandidateDocument.case_id == case_id).with_for_update())
        if doc is None:
            raise HTTPException(409, "Document changed during workflow. Try again.")
        row = db.get(DocumentReview, doc.document_id)
        if row is not None and not use_gemini and current_review(row.result):
            return row.result, "saved analysis"
        # Phase 3 already guards any Gemini request with synthetic fixture markers;
        # the client also confirmed the entire case is fictional.
        extracted = extract_document(bytes(doc.content), doc.extension)
        text, method, notes = extracted.text, extracted.method, extracted.notes
        result = analyze_document(text, method, notes, doc.document_type,
                    allowed_documents(checklist), form.form_data, use_gemini=use_gemini)
        result = add_diagnostics(result, extracted)
        result = compare_review(result, extracted, form.form_data)
        if row is None:
            row = DocumentReview(document_id=doc.document_id, case_id=case_id)
            db.add(row)
        row.result = result
        row.reviewed_at = datetime.now(timezone.utc)
        capture_replacement_review(db,case_id,doc,result,row.reviewed_at,"LangGraph")
        return result, "new analysis"

    try:
        graph = build_workflow(lambda _: info, process_document)
        # Explicitly disable LangSmith tracing; these records remain in local storage.
        with tracing_context(enabled=False):
            final = graph.invoke({"case_id": case_id, "gemini_ids": sorted(selected)})
        report = {**final["summary"], "steps": final["trace"]}
        run_id = str(uuid4())
        created = datetime.now(timezone.utc)
        db.add(WorkflowRun(run_id=run_id, case_id=case_id, created_at=created,
                          status="Awaiting Human Review", report=report))
        from backend.utils.form_revision_service import capture_workflow
        capture_workflow(db,case_id,form.form_data,run_id,created)
        db.commit()
        return {"run_id": run_id, "created_at": created,
                "status": "Awaiting Human Review", "report": report}
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(500, "Workflow results could not be saved.")
    except Exception:
        db.rollback()
        raise HTTPException(500, "Workflow could not finish. Existing saved reviews were not changed.")
# PHASE10_INTEGRATION
# PHASE11_1_INTEGRATION
# PHASE12_INTEGRATION
# PHASE14_INTEGRATION
# PHASE15_INTEGRATION
# PHASE16_INTEGRATION
# PHASE17_INTEGRATION
