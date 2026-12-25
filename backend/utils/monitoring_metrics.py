"""Pure reporting logic. No actions, verdicts, credentials or document contents."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean

IST = timezone(timedelta(hours=5, minutes=30), "IST")
STAGES = ["Collecting documents", "Awaiting workflow", "Awaiting package approval",
          "Approved for test export", "Handoff recorded", "Vendor response received", "BGV completed", "Correction requested"]
JOB_STATES = ["Pending", "Running", "Succeeded", "Needs review", "Failed", "Skipped"]

def as_utc(value):
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

def local_time(value):
    return as_utc(value).astimezone(IST).isoformat(timespec="seconds") if value is not None else None

def minutes_between(start, end):
    if start is None or end is None:
        return None
    value = (as_utc(end) - as_utc(start)).total_seconds()/60
    return value if value >= 0 else None

def groups(rows):
    out = defaultdict(list)
    for row in rows:
        out[row["case_id"]].append(row)
    return out

def counts(values):
    return dict(sorted(Counter(values).items()))

def avg(values):
    vals = [x for x in values if x is not None]
    return round(mean(vals), 2) if vals else None

def current_workflow(latest, docs, reviews, submitted):
    if not latest or not submitted or not docs:
        return False
    ids = sorted(d["document_id"] for d in docs)
    report_ids = sorted(str(d.get("document_id")) for d in (latest.get("documents") or []))
    return (ids == report_ids and latest.get("analyzed") == len(ids)
            and {r["document_id"] for r in reviews} == set(ids)
            and as_utc(latest["created_at"]) >= as_utc(submitted)
            and all(as_utc(r["reviewed_at"]) <= as_utc(latest["created_at"]) for r in reviews))

def derive_stage(submitted, current, handoff, latest):
    if handoff and handoff["stage"] == "Response received":
        return STAGES[5]
    if handoff and handoff["stage"] == "Handoff recorded":
        return STAGES[4]
    if not submitted:
        return STAGES[0]
    if not current:
        return STAGES[1]
    if handoff and handoff["stage"] == "Approved" and handoff.get("run_id") == latest["run_id"]:
        return STAGES[3]
    return STAGES[2]

def build_snapshot(data, filters, generated_at):
    """Every input is sanitized metadata. Cohort filter is applied before counting any related rows."""
    subs = {r["case_id"]:r for r in data["submissions"]}
    handoffs = {r["case_id"]:r for r in data["handoffs"]}
    enroll = {r["case_id"]:r for r in data["enrollments"]}
    docs, reviews, runs, jobs, emails, reports = (groups(data[k]) for k in
        ("documents","reviews","runs","jobs","emails","reports"))
    cases = []
    for c in data["cases"]:
        cid = c["case_id"]
        submitted = subs.get(cid, {}).get("submitted_at")
        ds, rs, ws, js, es = docs[cid], reviews[cid], runs[cid], jobs[cid], emails[cid]
        latest = max(ws,key=lambda r:(as_utc(r["created_at"]),r["run_id"])) if ws else None
        current = current_workflow(latest,ds,rs,submitted)
        h = handoffs.get(cid)
        stage = STAGES[7] if c["stored_case_status"] == "Correction requested" else STAGES[6] if c["stored_case_status"] == "Completed" else derive_stage(submitted,current,h,latest)
        mandatory = set(c.get("mandatory") or [])
        missing = sorted(mandatory - {d["document_type"] for d in ds})
        first = min((as_utc(r["created_at"]) for r in ws if submitted and as_utc(r["created_at"])>=as_utc(submitted)),default=None)
        e = enroll.get(cid)
        if filters.get("stage") and filters["stage"] != stage:
            continue
        cases.append({
            "case_id":cid,"bgv_type":c["bgv_type"],"vendor":c["vendor"],
            "created_at":local_time(c["created_at"]),"stage":stage,
            "stored_case_status":c["stored_case_status"],
            "submitted_at":local_time(submitted),"documents":len(ds),"reviewed":len(rs),
            "differences":sum(bool(r.get("difference")) for r in rs),
            "missing_mandatory":len(missing),"missing_labels":missing,
            "workflow_runs":len(ws),"workflow_current":current,
            "workflow_latest":local_time(latest["created_at"]) if latest else None,
            "first_review_minutes":minutes_between(submitted,first),
            "vendor_stage":h["stage"] if h else "Not prepared",
            "handoff_review_current":bool(h and current and h.get("run_id")==latest["run_id"]),
            "open_vendor_checks":int(h.get("open_checks",0)) if h else None,
            "vendor_reports":len(reports[cid]),
            "agent_enrolled":bool(e),"agent_enabled":bool(e and e["enabled"]),
            "jobs_succeeded":sum(j["state"]=="Succeeded" for j in js),
            "jobs_attention":sum(j["state"] in ("Needs review","Failed") for j in js),
            "emails_accepted":sum(m["status"]=="Sent" for m in es),
            "emails_attention":sum(m["status"] in ("Reserved","Uncertain - inspect Sent") for m in es)
        })
    ids = {c["case_id"] for c in cases}
    relevant = lambda key: [r for r in data[key] if r["case_id"] in ids]
    js, es, rs, ws = [relevant(key) for key in ("jobs","emails","reviews","runs")]
    stages = {name:sum(c["stage"]==name for c in cases) for name in STAGES}
    succ = sum(j["state"]=="Succeeded" for j in js)
    failed = sum(j["state"] in ("Needs review","Failed") for j in js)
    terminal = succ+failed
    providers = counts((r.get("provider") or "Unknown") for r in rs)
    job_counts = counts(j["state"] for j in js)
    email_counts = counts(m["status"] for m in es)
    daily = defaultdict(lambda:{"registrations":0,"submissions":0,"workflow_runs":0,"accepted_emails":0,"succeeded_jobs":0})
    def count_day(t, col):
        if t:
            daily[as_utc(t).astimezone(IST).date().isoformat()][col]+=1
    for c in cases:
        count_day(c["created_at"],"registrations")
        count_day(c["submitted_at"],"submissions")
    for w in ws:
        count_day(w["created_at"],"workflow_runs")
    for m in es:
        if m["status"]=="Sent":
            count_day(m["updated_at"],"accepted_emails")
    for j in js:
        if j["state"]=="Succeeded":
            count_day(j["updated_at"],"succeeded_jobs")
    by_action = defaultdict(Counter)
    for j in js:
        by_action[j["action"]][j["state"]]+=1
    by_email = defaultdict(Counter)
    for m in es:
        by_email[m["event"]][m["status"]]+=1
    summary = {"total_cases":len(cases),"submitted_cases":sum(bool(c["submitted_at"]) for c in cases),
      "collecting_cases":stages[STAGES[0]],"current_workflow_cases":sum(c["workflow_current"] for c in cases),
      "awaiting_package_approval":stages[STAGES[2]],"documents_uploaded":sum(c["documents"] for c in cases),
      "documents_reviewed":len(rs),"documents_with_differences":sum(bool(r.get("difference")) for r in rs),
      "missing_mandatory_labels":sum(c["missing_mandatory"] for c in cases),
      "jobs_succeeded":succ,"jobs_attention":failed,"job_success_rate_pct":round(100*succ/terminal,1) if terminal else None,
      "emails_accepted":email_counts.get("Sent",0),
      "email_attention":sum(m["status"] in ("Reserved","Uncertain - inspect Sent") for m in es),
      "handoffs_recorded":stages[STAGES[4]]+stages[STAGES[5]]+stages[STAGES[6]],"vendor_response_cases":stages[STAGES[5]]+stages[STAGES[6]],
      "completed_cases":stages[STAGES[6]],"correction_cases":stages[STAGES[7]],
      "vendor_reports":sum(c["vendor_reports"] for c in cases),
      "avg_submission_to_first_report_min":avg(c["first_review_minutes"] for c in cases),
      "avg_successful_job_turnaround_min":avg(minutes_between(j["created_at"],j["updated_at"]) for j in js if j["state"]=="Succeeded")}
    return {"generated_at":local_time(generated_at),"filters":filters,"summary":summary,"pipeline":stages,
        "bgv_types":counts(c["bgv_type"] for c in cases),"vendors":counts(c["vendor"] for c in cases),
        "providers":providers,"job_states":job_counts,"email_states":email_counts,
        "jobs_by_action":[{"action":k,**dict(v)} for k,v in sorted(by_action.items())],
        "emails_by_event":[{"event":k,**dict(v)} for k,v in sorted(by_email.items())],
        "daily_activity":[{"date":d,**v} for d,v in sorted(daily.items())],
        "cases":cases}
# PHASE10_INTEGRATION
# PHASE11_INTEGRATION
