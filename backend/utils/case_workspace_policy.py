"""Read-only progress derivation and bounded presentation of stored observations."""
from collections import Counter
from datetime import datetime,timezone
import re
from backend.utils.monitoring_metrics import as_utc,local_time
from backend.utils.discrepancy_policy import summarize_review,FIELDS,STATUSES,LEGACY

STAGES=("Policy review required","Collecting documents","Correction requested","Awaiting document review",
        "Awaiting package preparation","Awaiting vendor approval","Vendor access revoked","Vendor verification",
        "Awaiting signed report","Awaiting recruiter closure","Legacy vendor handoff","Background verification completed",
        "Closure record needs review","Awaiting vendor invitation")

def safe_text(value,limit=500):
    if value is None:return ""
    if not isinstance(value,(str,int,float,bool)):return ""
    s=" ".join(str(value).split())
    # Links, bearer credentials and private access tokens are not needed for reports.
    s=re.sub(r"(?i)\b(?:https?://|www\.)\S+","[link omitted]",s)
    s=re.sub(r"(?i)\b(?:staff_|vendor_|correction_)[A-Za-z0-9_-]{16,}","[access token omitted]",s)
    s=re.sub(r"(?i)\b(?:bearer\s+|token\s*[:=]\s*)[A-Za-z0-9_./+-]{16,}","[access token omitted]",s)
    return s[:limit]+("…" if len(s)>limit else "")

def current_review(run,sub,docs,reviews):
    if not run or not sub or not sub.get("submitted_at") or not docs:return False
    try:
        ids={x["document_id"] for x in docs}
        report=run.get("report") or {}
        listed=[x.get("document_id") for x in report.get("documents",[])]
        time=as_utc(run["created_at"])
        return (len(ids)==len(docs)==len(listed)==len(reviews)==report.get("analyzed_documents")
                and ids==set(listed)=={r["document_id"] for r in reviews}
                and as_utc(sub.get("updated_at") or sub["submitted_at"])<=time
                and as_utc(sub["submitted_at"])<=time
                and all(r.get("reviewed_at") and as_utc(r["reviewed_at"])<=time for r in reviews))
    except (TypeError,ValueError,KeyError,AttributeError):return False

def make_progress(case,sub,docs,reviews,run,handoff,closure,corrections,ready,exact_fresh=None):
    labels={x["document_type"] for x in docs}
    missing=sorted(set((case.get("document_checklist") or {}).get("mandatory",[]))-labels)
    current=current_review(run,sub,docs,reviews)
    current_package=bool(current and handoff and handoff.get("run_id")==run["run_id"] and not missing)
    if exact_fresh is not None:current_package=current_package and exact_fresh
    grant=bool(closure and closure.get("grant_id"))
    if grant and current_package:current_package=closure.get("fingerprint")==handoff.get("fingerprint")
    active=any(c.get("state")=="Requested" for c in corrections)
    items=(closure or {}).get("items") or []
    passed=sum(i.get("state")=="Passed" for i in items)
    all_passed=bool(items and passed==len(items) and any(i.get("kind")=="Document" for i in items)
                    and any(i.get("kind")=="Verification check" for i in items)
                    and all(str(i.get("comment") or "").strip() for i in items))
    closed=bool(closure and closure.get("closed_at"))
    consistent_closed=bool(closed and case.get("overall_status")=="Completed" and grant and closure.get("signed_report_id")
                           and all_passed and current_package and not active and not closure.get("revoked"))
    if consistent_closed:stage=STAGES[11]
    elif closed or case.get("overall_status")=="Completed":stage=STAGES[12]
    elif not ready:stage=STAGES[0]
    elif active:stage=STAGES[2]
    elif closure and closure.get("revoked"):stage=STAGES[6]
    elif not sub or not sub.get("submitted_at") or missing:stage=STAGES[1]
    elif not current:stage=STAGES[3]
    elif not current_package:stage=STAGES[4]
    elif not grant:
        stage=STAGES[10] if handoff.get("stage") in ("Handoff recorded","Response received") else STAGES[5]
    elif handoff.get("stage")=="Approved":stage=STAGES[13]
    elif closure.get("signed_report_id") and all_passed:stage=STAGES[9]
    elif all_passed:stage=STAGES[8]
    else:stage=STAGES[7]
    return {"stage":stage,"missing":missing,"documents":len(docs),"reviewed":len(reviews),
            "workflow_current":current,"package_current":current_package,"submitted":bool(sub and sub.get("submitted_at")),
            "correction_pending":active,"vendor_passed":passed,"vendor_total":len(items),
            "signed_report_recorded":bool(closure and closure.get("signed_report_id")),
            "closed":consistent_closed,"stored_status":case.get("overall_status") or "Unknown"}

def document_view(doc,review,item):
    result=(review or {}).get("result") or {}
    summary=summarize_review(result,doc["document_type"])
    rows=[]
    for line in (result.get("comparisons") or [])[:40]:
        field=line.get("field")
        if field not in FIELDS:continue
        status=line.get("status")
        if status not in STATUSES:status=LEGACY.get(line.get("observation"),"Not comparable")
        rows.append({"field":FIELDS[field],"form":safe_text(line.get("form_value"),1000),
                     "document":safe_text(line.get("document_value"),1000),"observation":status,
                     "reason":safe_text(line.get("reason"),500)})
    return {"document_id":doc["document_id"],"category":safe_text(doc["document_type"]),
        "filename":safe_text(doc.get("filename"),180),"uploaded_at":local_time(doc.get("uploaded_at")),
        "reviewed_at":local_time((review or {}).get("reviewed_at")),
        "provider":safe_text(result.get("provider") or "Not analyzed"),"method":safe_text(result.get("extraction_method") or result.get("method") or "Not recorded"),
        "suggested":safe_text(result.get("suggested_type") or "Not analyzed"),"category_observation":summary["category"],
        "quality":summary["quality"],"review_version":summary["version"],"matches":summary["text_matches"],"differences":summary["text_differences"],
        "not_comparable":summary["not_comparable"],"has_review":summary["available"],
        "vendor_state":safe_text((item or {}).get("state") or "Not assigned"),"fields":rows,
        "manual_inspection":bool(summary["available"])}

def correction_view(row):
    snap=row.get("prior_snapshot") or {}
    meta=snap.get("phase17")
    base={"request_id":row["request_id"],"type":"Form field" if meta else "Document",
          "state":safe_text(row.get("state")),"requested_at":local_time(row.get("created_at")),
          "completed_at":local_time(row.get("replaced_at")),"reason":safe_text(row.get("reason")),
          "field":safe_text(meta.get("field","").replace("_"," ").title()) if meta else safe_text(row.get("document_type")),
          "original":safe_text(meta.get("old_value"),1000) if meta else safe_text(row.get("original_filename")),
          "revised":safe_text(meta.get("new_value"),1000) if meta else safe_text(row.get("replacement_filename")),
          "comparisons":[],"first_review_at":None}
    if meta:
        base["first_review_at"]=local_time(meta.get("first_run_at"))
        for x in (meta.get("comparisons") or [])[:80]:
            for r in (x.get("rows") or [])[:40]:
                base["comparisons"].append({"document":safe_text(x.get("document")),"field":safe_text(r.get("field")),
                    "before":safe_text(r.get("before")),"after":safe_text(r.get("after"))})
    else:
        from backend.utils.discrepancy_policy import compare_snapshots
        info=snap.get("phase16") or {}
        if info.get("before") and info.get("after"):
            base["first_review_at"]=local_time(info.get("reviewed_at"))
            for r in compare_snapshots(info["before"],info["after"])["rows"]:
                base["comparisons"].append({"document":base["field"],"field":safe_text(r.get("field")),
                   "before":safe_text(r.get("before")),"after":safe_text(r.get("after"))})
    # Historical 'Requested' with a completion timestamp is a consistency issue; do not silently change state.
    base["state_attention"]=base["state"]=="Requested" and bool(base["completed_at"] or base["first_review_at"])
    return base

def overview_summary(cases):
    groups={}
    for c in cases:
        x=groups.setdefault(c["company"],{"company":c["company"],"total":0,"completed":0,"in_progress":0,"attention":0})
        x["total"]+=1
        x["completed"]+=int(c["closed"])
        x["in_progress"]+=int(not c["closed"])
        x["attention"]+=int(c["stage"] in (STAGES[0],STAGES[2],STAGES[6],STAGES[12]))
    return {"total":len(cases),"completed":sum(x["closed"] for x in cases),
        "in_progress":sum(not x["closed"] for x in cases),
        "corrections":sum(x["correction_pending"] for x in cases),
        "companies":sorted(groups.values(),key=lambda x:x["company"]),
        "stages":dict(Counter(x["stage"] for x in cases))}
