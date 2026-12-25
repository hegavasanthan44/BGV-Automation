"""Small dependency-safe query used by Phase 7 and Phase 10."""
from sqlalchemy import select
from backend.models.correction import DocumentCorrection

def active_correction(db,cid):
    return db.scalar(select(DocumentCorrection.request_id).where(
        DocumentCorrection.case_id==cid,DocumentCorrection.state=="Requested"))

def guard_legacy_handoff(db,cid):
    """After any correction, future handoff authorization belongs to Phase 10, never legacy manual routes."""
    from fastapi import HTTPException
    if db.scalar(select(DocumentCorrection.request_id).where(DocumentCorrection.case_id==cid).limit(1)):
        raise HTTPException(409,"This case has Phase 11 correction history. Use Vendor Closure for the revised grant.")
