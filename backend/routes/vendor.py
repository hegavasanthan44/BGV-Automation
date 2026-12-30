"""Local fictional vendor handoff; API actions are usable by future orchestration."""
from backend.utils.company_collection_service import include_company_form
from backend.utils import gemini_original_policy as original_ai
from backend.utils.company_policy_service import require_collection_ready
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, File, Form, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models.db_models import VerificationCase
from backend.models.candidate_models import CandidateDocument, CandidateSubmission
from backend.models.document_review import DocumentReview
from backend.models.workflow_run import WorkflowRun
from backend.models.vendor_handoff import VendorHandoff, VendorEvent, VendorReport, now
from backend.utils.vendor_handoff import (build_manifest, validate_inventory, fingerprint,
    draft, package, transition, validate_report, safe_name, CHECK_STATES, MAX_REPORT_BYTES)

router = APIRouter(prefix="/vendor", tags=["Vendor handoff - synthetic prototype"])

class Confirm(BaseModel):
    synthetic_only: bool = False

class Approval(Confirm):
    manifest_fingerprint: str
    human_reviewed: bool = False

class RecordHandoff(Confirm):
    manifest_fingerprint: str
    manual_handoff_confirmed: bool = False
    vendor_reference: str = Field(default="", max_length=120)

class CheckUpdate(Confirm):
    check_name: str = Field(max_length=150)
    state: str
    note: str = Field(default="", max_length=500)

def guard(value):
    if not value:
        raise HTTPException(400, "Confirm fictional test data only.")

def case_lock(db, cid, allow_phase11_prepare=False):
    case = db.scalar(select(VerificationCase).where(VerificationCase.case_id == cid).with_for_update())
    if case is None:
        raise HTTPException(404, "Case not found.")
    from backend.utils.closure_service import freeze_guard
    freeze_guard(db, cid)
    from backend.utils.original_vendor_service import deny_original
    deny_original(db,cid)
    if not allow_phase11_prepare:
        from backend.utils.correction_guard import guard_legacy_handoff
        guard_legacy_handoff(db,cid)
    return case

def current_manifest(db, case):
    require_collection_ready(db, case)
    sub = db.get(CandidateSubmission, case.case_id)
    if not sub or not sub.submitted_at:
        raise HTTPException(409, "Finalize candidate submission first.")
    from backend.utils.original_vendor_service import is_original_case
    if is_original_case(db,case.case_id):
        raise HTTPException(409,"Original-document pilot stops at document analysis. Fictional vendor export is not authorized.")
    run = db.scalar(select(WorkflowRun).where(WorkflowRun.case_id == case.case_id)
                    .order_by(WorkflowRun.created_at.desc(), WorkflowRun.run_id.desc()).limit(1))
    if run is None or sub.updated_at > run.created_at:
        raise HTTPException(409, "Run a fresh LangGraph document review for the current submission first.")
    fields = (CandidateDocument.document_id, CandidateDocument.document_type,
              CandidateDocument.filename, CandidateDocument.size_bytes, CandidateDocument.sha256)
    docs = [dict(r) for r in db.execute(select(*fields).where(
        CandidateDocument.case_id == case.case_id)).mappings()]
    reviews = db.execute(select(DocumentReview.document_id, DocumentReview.reviewed_at).where(
        DocumentReview.case_id == case.case_id)).all()
    review_ids = {r.document_id for r in reviews}
    if any(d["document_id"] not in review_ids for d in docs) or any(
            r.reviewed_at > run.created_at for r in reviews):
        raise HTTPException(409, "Document reviews changed. Rerun LangGraph before handoff.")
    mandatory = set(case.document_checklist.get("mandatory", []))
    if not mandatory <= {d["document_type"] for d in docs}:
        raise HTTPException(409, "Mandatory upload labels are missing.")
    try:
        validate_inventory(docs, run.report)
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    checks = [str(c["check_name"]) for c in case.verification_checklist if c.get("check_name")]
    manifest=build_manifest(case.case_id, case.bgv_type, case.vendor_name, run.run_id, docs, run.report, checks)
    return include_company_form(db,case,sub,manifest)

def get_row(db, cid):
    row = db.get(VendorHandoff, cid)
    if not row:
        raise HTTPException(409, "Prepare the vendor handoff first.")
    return row

def event(db, row, name, details=None):
    db.add(VendorEvent(event_id=str(uuid4()), case_id=row.case_id, event=name, details=details or {}))
    row.updated_at = now()

def fresh(db, case, row, expected):
    if expected != row.fingerprint or fingerprint(current_manifest(db, case)) != row.fingerprint:
        raise HTTPException(409, "The review or inventory changed. Prepare and approve a fresh package.")

def move(row, action):
    try:
        row.stage = transition(row.stage, action)
    except ValueError as exc:
        raise HTTPException(409, str(exc))

def view(row):
    return {"stage": row.stage, "fingerprint": row.fingerprint, "manifest": row.manifest,
            "draft": draft(row.manifest), "checks": row.checks,
            "vendor_reference": row.vendor_reference, "updated_at": row.updated_at}

@router.get("/cases/{cid}")
def status(cid: str, db: Session = Depends(get_db)):
    if db.get(VerificationCase, cid) is None:
        raise HTTPException(404, "Case not found.")
    row = db.get(VendorHandoff, cid)
    events = db.scalars(select(VendorEvent).where(VendorEvent.case_id == cid)
                       .order_by(VendorEvent.created_at.desc()).limit(100)).all()
    reports = db.execute(select(VendorReport.report_id, VendorReport.filename,
        VendorReport.size_bytes, VendorReport.sha256, VendorReport.created_at).where(
        VendorReport.case_id == cid).order_by(VendorReport.created_at.desc())).mappings()
    return {"handoff": view(row) if row else None,
            "events": [{"event": e.event, "details": e.details, "created_at": e.created_at} for e in events],
            "reports": [dict(r) for r in reports]}

@router.post("/cases/{cid}/prepare")
def prepare(cid: str, req: Confirm, db: Session = Depends(get_db)):
    guard(req.synthetic_only)
    case = case_lock(db, cid, allow_phase11_prepare=True)
    row = db.get(VendorHandoff, cid)
    if row and row.stage in ("Handoff recorded", "Response received"):
        raise HTTPException(409, "A handoff is already recorded; it cannot be replaced.")
    manifest = current_manifest(db, case)
    digest = fingerprint(manifest)
    if row and row.fingerprint == digest:
        return view(row)
    checks = [{"check_name": name, "state": "Pending", "note": ""} for name in manifest["checks"]]
    if not row:
        row = VendorHandoff(case_id=cid, stage="Prepared", manifest=manifest, fingerprint=digest, checks=checks)
        db.add(row)
        db.flush()
    else:
        row.stage, row.manifest, row.fingerprint, row.checks = "Prepared", manifest, digest, checks
    event(db, row, "Handoff prepared", {"workflow_run_id": manifest["workflow_run_id"], "fingerprint": digest})
    db.commit()
    return view(row)

@router.post("/cases/{cid}/approve")
def approve(cid: str, req: Approval, db: Session = Depends(get_db)):
    guard(req.synthetic_only and req.human_reviewed)
    case = case_lock(db, cid)
    row = get_row(db, cid)
    fresh(db, case, row, req.manifest_fingerprint)
    move(row, "approve")
    event(db, row, "Human approved test package", {"fingerprint": row.fingerprint})
    db.commit()
    return view(row)

@router.post("/cases/{cid}/package")
def download(cid: str, req: Approval, db: Session = Depends(get_db)):
    guard(req.synthetic_only and req.human_reviewed)
    case = case_lock(db, cid)
    row = get_row(db, cid)
    if row.stage != "Approved":
        raise HTTPException(409, "Approve the test package before exporting.")
    fresh(db, case, row, req.manifest_fingerprint)
    def read_doc(doc_id):
        data = db.scalar(select(CandidateDocument.content).where(
            CandidateDocument.case_id == cid, CandidateDocument.document_id == doc_id))
        if data is None:
            raise ValueError("Document no longer exists.")
        return bytes(data)
    try:
        content = package(row.manifest, read_doc)
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    event(db, row, "Test archive generated", {"fingerprint": row.fingerprint})
    db.commit()
    return Response(content, media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="{safe_name(cid)}_TEST.zip"',
        "Cache-Control": "no-store"})

@router.post("/cases/{cid}/record-handoff")
def record_handoff(cid: str, req: RecordHandoff, db: Session = Depends(get_db)):
    guard(req.synthetic_only and req.manual_handoff_confirmed)
    case = case_lock(db, cid)
    row = get_row(db, cid)
    fresh(db, case, row, req.manifest_fingerprint)
    move(row, "record_handoff")
    row.vendor_reference = req.vendor_reference.strip() or None
    row.checks = [{**c, "state": "Requested"} for c in row.checks]
    case.vendor_status = "In Progress"
    event(db, row, "Manual test handoff recorded", {"reference": row.vendor_reference})
    db.commit()
    return view(row)

@router.post("/cases/{cid}/check")
def update_check(cid: str, req: CheckUpdate, db: Session = Depends(get_db)):
    guard(req.synthetic_only)
    case_lock(db, cid)
    row = get_row(db, cid)
    if row.stage not in ("Handoff recorded", "Response received"):
        raise HTTPException(409, "Record manual handoff first.")
    if req.state not in CHECK_STATES or req.check_name not in {c["check_name"] for c in row.checks}:
        raise HTTPException(400, "Unknown check or tracking state.")
    row.checks = [{**c, "state": req.state, "note": req.note.strip()} if c["check_name"] == req.check_name else c for c in row.checks]
    event(db, row, "Check tracking updated", {"check_name": req.check_name, "state": req.state})
    db.commit()
    return view(row)

@router.post("/cases/{cid}/reports", status_code=201)
def upload_report(cid: str, synthetic_only: bool = Form(False), file: UploadFile = File(...), db: Session = Depends(get_db)):
    guard(synthetic_only)
    case_lock(db, cid)
    row = get_row(db, cid)
    if row.stage not in ("Handoff recorded", "Response received"):
        raise HTTPException(409, "Record manual handoff first.")
    data = file.file.read(MAX_REPORT_BYTES + 1)
    try:
        sha = validate_report(data)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if db.scalar(select(VendorReport.report_id).where(VendorReport.case_id == cid, VendorReport.sha256 == sha)):
        raise HTTPException(409, "This report was already uploaded.")
    rid = str(uuid4())
    filename = safe_name(file.filename or "report.pdf")
    db.add(VendorReport(report_id=rid, case_id=cid, filename=filename, sha256=sha, size_bytes=len(data), content=data))
    if row.stage == "Handoff recorded":
        move(row, "record_response")
    event(db, row, "Fictional vendor report stored", {"report_id": rid, "filename": filename})
    db.commit()
    return {"report_id": rid, "stage": row.stage, "message": "Report stored for human review; no verification decision."}

@router.post("/cases/{cid}/reports/{rid}/download")
def report_download(cid: str, rid: str, req: Confirm, db: Session = Depends(get_db)):
    guard(req.synthetic_only)
    from backend.utils.original_vendor_service import deny_original
    deny_original(db,cid)
    row = db.scalar(select(VendorReport).where(VendorReport.case_id == cid, VendorReport.report_id == rid))
    if row is None:
        raise HTTPException(404, "Report not found.")
    return Response(bytes(row.content), media_type="application/octet-stream", headers={
        "Content-Disposition": f'attachment; filename="{safe_name(row.filename)}"',
        "Cache-Control": "no-store"})
# PHASE10_INTEGRATION
# PHASE11_INTEGRATION
# PHASE12_INTEGRATION
# PHASE13_INTEGRATION
# PHASE17_INTEGRATION
