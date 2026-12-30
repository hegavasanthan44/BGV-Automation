from backend.utils.company_collection_service import save_company_data, verify_company_data
from backend.utils.company_policy_service import case_metadata, require_collection_ready
from datetime import datetime, timedelta, timezone
import hashlib
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.db_models import VerificationCase
from backend.models.candidate_models import (
    CandidateAccess, CandidateSubmission, CandidateDocument
)
from backend.models.candidate_form import CandidateForm
from backend.models.agent import AgentEnrollment
from backend.models.upload_check import UploadCheck, CandidateActivity
from backend.utils.upload_check_service import check_upload
from backend.utils.candidate_security import (
    new_token, token_digest, validate_upload, allowed_documents,
    missing_documents, MAX_BYTES, MAX_FILES
)

from backend.utils.bgv_pdf_service import sync_form, downloads, applies, managed, rows, generated_id
from backend.utils import gemini_original_policy as original_ai
from backend.models.original_case_email import OriginalCaseEmailRoute

router = APIRouter(prefix="/candidate", tags=["Candidate"])
bearer = HTTPBearer(auto_error=False)
PORTAL_URL = "http://127.0.0.1:8502/"
LINK_DAYS = 7


def now():
    return datetime.now(timezone.utc)


def issue_link(db, case_id, token=None):
    """Call in transaction with the case locked, or while creating a new case."""
    token = token or new_token()
    expiry = now() + timedelta(days=LINK_DAYS)
    access = db.get(CandidateAccess, case_id)
    if access is None:
        access = CandidateAccess(case_id=case_id)
        db.add(access)
    access.token_hash = token_digest(token)
    access.expires_at = expiry
    access.created_at = now()
    return {"candidate_link": f"{PORTAL_URL}?token={token}", "expires_at": expiry}


def authenticated_case(db, credentials, lock=False):
    if credentials is None or not (20 <= len(credentials.credentials) <= 200):
        raise HTTPException(401, "Invalid or expired candidate link.")
    digest = token_digest(credentials.credentials)
    case_id = db.scalar(select(CandidateAccess.case_id).where(
        CandidateAccess.token_hash == digest
    ))
    if case_id is None:
        raise HTTPException(401, "Invalid or expired candidate link.")
    query = select(VerificationCase).where(VerificationCase.case_id == case_id)
    if lock:
        query = query.with_for_update()
    case = db.scalar(query)
    # Recheck token after acquiring case lock; rotation uses the same lock.
    access = db.get(CandidateAccess, case_id, populate_existing=True)
    if (case is None or access is None or access.token_hash != digest
            or access.expires_at <= now()):
        raise HTTPException(401, "Invalid or expired candidate link.")
    return case


def documents_for_case(db, case_id):
    # Select metadata only (never the binary file content).
    statement = select(
        CandidateDocument.document_id, CandidateDocument.document_type,
        CandidateDocument.filename, CandidateDocument.size_bytes,
        CandidateDocument.uploaded_at
    ).where(CandidateDocument.case_id == case_id).order_by(
        CandidateDocument.uploaded_at
    )
    return [dict(row) for row in db.execute(statement).mappings()]


def submission_summary(db, case):
    form = db.get(CandidateSubmission, case.case_id)
    docs = documents_for_case(db, case.case_id)
    checks = db.scalars(select(UploadCheck).where(UploadCheck.case_id == case.case_id,
        UploadCheck.document_id.is_not(None)).order_by(UploadCheck.created_at)).all()
    by_id = {x.document_id:x for x in checks}
    for doc in docs:
        check = by_id.get(doc["document_id"])
        generated = doc["document_type"]=="BGV Form" and doc["document_id"]==generated_id(case)
        doc["upload_check"] = check.outcome if check else ("System generated" if generated else "Not checked at upload")
        doc["detected_category"] = check.detected if check else ("BGV Form" if generated else "—")
    received = {doc["document_type"] for doc in docs}
    access = db.get(CandidateAccess, case.case_id)
    return {
        "form_saved": form is not None,
        "submitted": form is not None and form.submitted_at is not None,
        "submitted_at": form.submitted_at if form else None,
        "documents": docs,
        "missing_mandatory": missing_documents(case.document_checklist, received),
        "conditional_for_review": case.document_checklist.get("conditional", []),
        "link_expires_at": access.expires_at if access else None
    }


def ensure_editable(db, case_id):
    submission = db.get(CandidateSubmission, case_id)
    if submission and submission.submitted_at is not None:
        raise HTTPException(409, "This submission has been finalized.")
    return submission


@router.get("/portal")
def portal(credentials: HTTPAuthorizationCredentials = Depends(bearer),
           db: Session = Depends(get_db)):
    case = authenticated_case(db, credentials)
    form = db.get(CandidateSubmission, case.case_id)
    return {
        "case_id": case.case_id,
        "candidate_name": case.candidate_name,
        "bgv_type": case.bgv_type,
        **case_metadata(db, case),
        "document_checklist": case.document_checklist,
        "form_data": form.form_data if form else None,
        "sample_pdf_downloads": downloads(db,case),
        "gemini_original_available": original_ai.configured(case.case_id),
        "gemini_visual_available": original_ai.visual_configured(case.case_id),
        "gemini_automatic_available": original_ai.automatic_configured(case.case_id),
        "gemini_processing_notice_version": original_ai.NOTICE_VERSION,
        "gemini_processing_notice": original_ai.NOTICE_TEXT,
        "original_document_pilot":bool(db.get(OriginalCaseEmailRoute,case.case_id)) or original_ai.original_case(case.case_id,form.form_data if form else {}),
        **submission_summary(db, case)
    }


@router.put("/form")
def save_form(form: CandidateForm,
              credentials: HTTPAuthorizationCredentials = Depends(bearer),
              db: Session = Depends(get_db)):
    case = authenticated_case(db, credentials, lock=True)
    submission = ensure_editable(db, case.case_id)
    if not form.consent:
        raise HTTPException(400, "Consent is required before saving.")
    if case.bgv_type == "Full" and (
        not form.education_details or not form.employment_details
    ):
        raise HTTPException(400, "For Full BGV, provide education and employment details.")
    if form.gemini_original_consent and not original_ai.configured(case.case_id):
        raise HTTPException(409,"Original document Gemini processing is not authorized for this case.")
    try:
        original_ai.validate_visual_consent(case.case_id, form.gemini_original_consent,
                                            form.gemini_visual_consent)
    except ValueError as error:
        raise HTTPException(409, str(error)) from None
    values = save_company_data(db,case,submission,form,documents_for_case(db,case.case_id))
    if not form.gemini_visual_consent:
        values.pop("gemini_visual_consent", None)
    if not form.gemini_original_consent:
        values.pop("gemini_original_consent",None)
    if db.get(OriginalCaseEmailRoute,case.case_id) or original_ai.original_case(case.case_id,submission.form_data if submission else {}):
        values["original_document_pilot"]=True
    if submission is None:
        submission = CandidateSubmission(case_id=case.case_id)
        db.add(submission)
    submission.form_data = values
    sync_form(db,case,values)
    submission.updated_at = now()
    db.add(CandidateActivity(activity_id=str(uuid4()),case_id=case.case_id))
    db.commit()
    return {"message": "Candidate form saved."}


@router.post("/documents", status_code=201)
def upload_document(
    document_type: str = Form(...),
    file: UploadFile = File(...),
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db)
):
    try:
        case = authenticated_case(db, credentials, lock=True)
        submission=ensure_editable(db, case.case_id)
        if (db.get(OriginalCaseEmailRoute,case.case_id) or original_ai.in_scope(case.case_id)) and not (submission and submission.form_data.get("original_document_pilot")):
            raise HTTPException(409,"Save the pilot form before uploading documents.")
        if document_type not in allowed_documents(case.document_checklist):
            raise HTTPException(400, "Document type is not in this case checklist.")
        if applies(case) and document_type == "BGV Form" and any(managed(d,case) for d in rows(db,case)):
            raise HTTPException(409,"System-generated form is already attached; edit the digital form instead.")
        docs = documents_for_case(db, case.case_id)
        if len(docs) >= MAX_FILES:
            raise HTTPException(400, "Maximum 40 documents per case.")
        data = file.file.read(MAX_BYTES + 1)
        try:
            filename, extension = validate_upload(file.filename, data)
        except ValueError as error:
            raise HTTPException(400, str(error))
        digest = hashlib.sha256(data).hexdigest()
        duplicate = db.scalar(select(CandidateDocument.document_id).where(
            CandidateDocument.case_id == case.case_id,
            CandidateDocument.document_type == document_type,
            CandidateDocument.sha256 == digest
        ))
        if duplicate:
            raise HTTPException(409, "This file is already uploaded for this document type.")
        # Same exact file cannot satisfy two distinct mandatory document labels.
        other_type = db.scalar(select(CandidateDocument.document_id).where(
            CandidateDocument.case_id == case.case_id,
            CandidateDocument.sha256 == digest
        ))
        if other_type:
            raise HTTPException(409, "This exact file is already uploaded under another type.")
        doc_id = str(uuid4())
        observation = check_upload(db,case,document_type,filename,extension,data,doc_id)
        db.add(CandidateDocument(
            document_id=doc_id, case_id=case.case_id, document_type=document_type,
            filename=filename, extension=extension, size_bytes=len(data),
            sha256=digest, content=data
        ))
        db.commit()
        return {"message": "Document received.", "document_id": doc_id, "upload_check": observation}
    finally:
        file.file.close()


@router.delete("/documents/{document_id}")
def remove_document(document_id: str,
                    credentials: HTTPAuthorizationCredentials = Depends(bearer),
                    db: Session = Depends(get_db)):
    case = authenticated_case(db, credentials, lock=True)
    ensure_editable(db, case.case_id)
    document = db.scalar(select(CandidateDocument).where(
        CandidateDocument.document_id == document_id,
        CandidateDocument.case_id == case.case_id
    ))
    if document is None:
        raise HTTPException(404, "Document not found.")
    if applies(case) and managed(document,case):
        raise HTTPException(409,"Edit the digital form instead of removing its generated PDF.")
    db.delete(document)
    db.commit()
    return {"message": "Document removed."}


@router.post("/submit")
def finalize_submission(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
    processing_notice_version: str | None = None
):
    case = authenticated_case(db, credentials, lock=True)
    require_collection_ready(db, case)
    submission = ensure_editable(db, case.case_id)
    if not submission or not submission.form_data.get("consent"):
        raise HTTPException(400, "Save the candidate form first.")
    verify_company_data(db,case,submission)
    summary = submission_summary(db, case)
    if summary["missing_mandatory"]:
        raise HTTPException(400, "Missing mandatory documents: " +
                            ", ".join(summary["missing_mandatory"]))
    # Only the server records the notice version at final submission.
    # The version identifies the information displayed, not a fabricated consent.
    auto = original_ai.automatic_configured(case.case_id)
    if auto:
        if processing_notice_version != original_ai.NOTICE_VERSION:
            raise HTTPException(409, "Reload the submission page to view the current AI processing notice.")
        submission.form_data = {**submission.form_data,
            original_ai.NOTICE_FIELD: original_ai.NOTICE_VERSION}
        if db.get(AgentEnrollment, case.case_id) is None:
            # Enrollment is analysis-only; do not authorize email or vendor sharing.
            db.add(AgentEnrollment(case_id=case.case_id, enabled=True,
                                   email_allowed=False, gemini_allowed=True))
    submission.submitted_at = now()
    submission.updated_at = now()
    case.document_status = "Received"
    case.overall_status = "Awaiting AI Review"
    db.commit()
    return {"message": "Submission received. Automatic Gemini review queued for the background worker."
            if auto else "Submission received. Awaiting AI and human review."}
# PHASE12_INTEGRATION
# PHASE13_INTEGRATION
# PHASE19_2_INTEGRATION
