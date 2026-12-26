"""Bind drafts to the existing reviewed document and retain replacement comparison history."""
from sqlalchemy import select
from backend.models.correction import DocumentCorrection
from backend.utils.discrepancy_policy import summarize_review,attach_first_review,compare_snapshots

def capture_replacement_review(db,case_id,doc,result,reviewed_at,source):
    # Caller already holds the case lock in the original review/workflow transaction.
    r=db.scalar(select(DocumentCorrection).where(
        DocumentCorrection.case_id==case_id,DocumentCorrection.state=="Replaced",
        DocumentCorrection.replacement_document_id==doc.document_id).with_for_update())
    if not r:return
    if r.replacement_sha256!=doc.sha256:return
    before=summarize_review(r.original_review,r.document_type)
    after=summarize_review(result,r.document_type)
    updated,changed=attach_first_review(r.prior_snapshot,before,after,reviewed_at.isoformat(),source)
    if changed:r.prior_snapshot=updated

def history_comparison(r,current_results):
    meta=(r.prior_snapshot or {}).get("phase16") or {}
    before=meta.get("before") or summarize_review(r.original_review,r.document_type)
    after=meta.get("after")
    current=current_results.get(r.replacement_document_id)
    if after:
        result=compare_snapshots(before,after)
        result["source"]=meta.get("source")
        result["reviewed_at"]=meta.get("reviewed_at")
        result["snapshot"]="First saved replacement review (retained)"
        if current is not None:
            result["current_review"]=summarize_review(current,r.document_type)
    elif current is not None:
        result=compare_snapshots(before,summarize_review(current,r.document_type))
        result["snapshot"]="Current historical review (not frozen at first reanalysis)"
        result["state"]="Current review available; no frozen first-review snapshot"
    else:
        result=compare_snapshots(before,None)
        if r.state=="Replaced":result["snapshot"]="No replacement review available yet, or historical replacement superseded."
        else:result["snapshot"]="Awaiting replacement upload."
    return result
