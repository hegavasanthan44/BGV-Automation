"""Deterministic draft suggestions from saved AI observations; never send or decide."""
import copy
import hashlib
import json
from backend.utils.correction_policy import classification_state

VERSION="16.0"
FIELDS={"full_name":"Full name","date_of_birth":"Date of birth","graduation_year":"Graduation year",
        "qualification":"Qualification","institution":"Institution","employer":"Employer",
        "role":"Designation","employment_start":"Employment start date","employment_end":"Employment end date",
        "current_address":"Current address","permanent_address":"Permanent address",
        "address_unspecified":"Unspecified address"}
STATUSES={"Text match","Text differs","Missing in document","No saved reference","Conflicting document values",
          "Conflicting form values","Unclear format","Extraction needs review","Category needs review","Ambiguous address",
          "Not comparable"}
LEGACY={"Same text value":"Text match","Value differs":"Text differs","Not comparable":"Not comparable"}

def review_digest(result):
    return hashlib.sha256(json.dumps(result or {},sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")).hexdigest()

def summarize_review(result,declared):
    if not result:
        return {"available":False,"version":None,"category":"Not analyzed","fields":{},
                "text_differences":0,"not_comparable":0,"text_matches":0,"quality":"No saved review"}
    category=classification_state(result.get("suggested_type"),result.get("type_observation")=="Different label",declared)
    fields={}
    for item in result.get("comparisons",[]):
        key=item.get("field")
        if key not in FIELDS:continue
        status=item.get("status")
        if status not in STATUSES:status=LEGACY.get(item.get("observation"),"Not comparable")
        if key in fields and status!=fields[key]:
            fields[key]="Not comparable"
        else:fields[key]=status
    quality=result.get("extraction_quality") or {}
    # Persist only controlled diagnostics, not document or form text.
    raw_quality=quality.get("observation","")
    if not quality:extraction="Historical / unknown"
    elif quality.get("partial") or str(raw_quality).startswith(("No readable","OCR caution")):extraction="Extraction needs review"
    else:extraction="Text available / inspect"
    return {"available":True,"version":result.get("field_comparison_version") or "legacy",
            "category":category,"fields":fields,"quality":extraction,
            "text_differences":sum(v=="Text differs" for v in fields.values()),
            "text_matches":sum(v=="Text match" for v in fields.values()),
            "not_comparable":sum(v not in ("Text match","Text differs") for v in fields.values())}

def names(fields,status):
    return [FIELDS[k] for k,v in fields.items() if v==status]

def make_draft(summary):
    """Use saved statuses, not document values; do not demand replacement without inspection."""
    fields=summary.get("fields",{})
    difference=names(fields,"Text differs")
    missing=names(fields,"Missing in document")
    if not summary.get("available"):
        return {"kind":"Review first","draft":"Review the original document before deciding whether a replacement is needed."}
    if summary.get("quality")=="Extraction needs review":
        return {"kind":"Review first","draft":"The text extraction was incomplete or uncertain. Inspect the original and provide a clearer test copy only if the original is unreadable."}
    if summary["category"]=="Mismatch":
        return {"kind":"Replacement candidate","draft":"The uploaded document appears to have a different category. Inspect the original and upload the correct requested test document only if the category is incorrect."}
    if summary["category"].startswith("Unknown"):
        return {"kind":"Review first","draft":"The document category could not be identified reliably. Check the original and provide a clearer or correct fictional file only if needed."}
    if difference:
        text="Check the saved form and document for: "+", ".join(difference)+". "
        text+="If the document is incorrect, upload the correct test replacement. If the form is incorrect, contact the recruiter; do not alter valid evidence."
        return {"kind":"Replacement candidate","draft":text[:500]}
    if missing:
        text="Review whether these labelled fields are present and relevant: "+", ".join(missing)+". Provide a clearer or appropriate fictional copy only if required after manual inspection."
        return {"kind":"Review first","draft":text[:500]}
    if summary.get("not_comparable"):
        return {"kind":"Review first","draft":"Some fields could not be compared reliably. Check the saved reference, document layout or conflicting values. Request replacement only if a human reviewer confirms it is needed."}
    return {"kind":"No reported text difference","draft":""}

def document_discrepancy(result,declared):
    summary=summarize_review(result,declared)
    return {**summary,**make_draft(summary),"review_digest":review_digest(result)}

def compare_snapshots(before,after):
    if not after:
        return {"state":"Awaiting replacement review","rows":[],"now_match":None,"new_differences":None}
    comparable=(before.get("available") and after.get("available") and
                before.get("version")==after.get("version") and before.get("version") in ("15.0","15.1-gemini"))
    old,new=before.get("fields",{}),after.get("fields",{})
    rows=[{"field":FIELDS[k],"before":old.get(k,"Not evaluated"),"after":new.get(k,"Not evaluated")}
          for k in FIELDS if k in old or k in new]
    return {"state":"First review captured" if comparable else "Reviews use different or historical comparison rules",
            "rows":rows,"before_category":before.get("category"),"after_category":after.get("category"),
            "now_match":sum(v=="Text differs" and new.get(k)=="Text match" for k,v in old.items()) if comparable else None,
            "new_differences":sum(v=="Text differs" and old.get(k)!="Text differs" for k,v in new.items()) if comparable else None,
            "remaining_differences":after.get("text_differences",0),
            "remaining_not_comparable":after.get("not_comparable",0)}

def attach_first_review(prior,before,after,reviewed_at,source):
    """Copy JSONB metadata; preserve existing vendor snapshot and first after observation."""
    updated=copy.deepcopy(prior or {})
    meta=updated.get("phase16") or {"version":VERSION,"before":before,"captured_after_upgrade":True}
    if "after" in meta:return updated,False
    meta={**meta,"after":copy.deepcopy(after),"reviewed_at":reviewed_at,"source":source}
    updated["phase16"]=meta
    return updated,True
# PHASE19_INTEGRATION
