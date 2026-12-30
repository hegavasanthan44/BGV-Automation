"""Presentation only: exhibit saved operational milestones, not verification decisions."""
from backend.utils.hr_comparison_policy import evidence_key, supported_fields

STEPS = ("Document collection", "HR review", "With vendor", "Vendor results received",
         "Final report review", "Closed")

# Map known persisted states, deliberately leaving unknown/inconsistent cases unclassified.
STAGE_INDEX = {
    "Collecting documents": 0,
    "Correction requested": 0,
    "Awaiting document review": 1,
    "Awaiting package preparation": 1,
    "Awaiting vendor approval": 1,
    "Awaiting vendor invitation": 1,
    "Vendor access revoked": 1,
    "Legacy vendor handoff": 2,
    "Vendor verification": 2,
    "Awaiting signed report": 3,
    "Awaiting recruiter closure": 4,
    "Background verification completed": 5,
}

def journey(case, signed_report=None, signed_report_record_missing=False):
    """Active stage never advances based on AI colors or an HR comparison note."""
    stage = case.get("stage")
    if stage in ("Policy review required", "Closure record needs review") or signed_report_record_missing:
        idx = None
    else:
        idx = STAGE_INDEX.get(stage)
    if idx is not None:
        # A recorded stage may be historical/inconsistent. Do not imply that
        # a downstream milestone has been reached without its prerequisites.
        if case.get("correction_pending") or not case.get("submitted") or case.get("missing"):
            idx = 0
        elif idx >= 2 and not (case.get("workflow_current") and case.get("package_current")):
            idx = 1
        elif idx >= 4 and not (case.get("signed_report_recorded") and signed_report):
            idx = None
        elif idx == 5 and not case.get("closed"):
            idx = None
    statuses = []
    for i, label in enumerate(STEPS):
        if idx is None:
            state = "unconfirmed"
        elif idx == 5:
            state = "reached"
        elif i < idx:
            state = "reached"
        elif i == idx:
            state = "current"
        else:
            state = "pending"
        statuses.append({"label": label, "state": state})
    return {"active_index": idx, "steps": statuses, "recorded_stage": stage or "Unknown"}

def hr_evidence_context(case_id, document, review, form):
    if not isinstance(form, dict) or not review or not document.get("sha256"):
        return None
    result = review.get("result") or {}
    fields = supported_fields(result, form)
    if not fields:
        return None
    return {"document_id": document["document_id"],
            "evidence_key": evidence_key(case_id, document["document_id"], document["sha256"],
                                         form, result, review["reviewed_at"]),
            "fields": {x["field"] for x in fields}}

def hr_annotation_summary(context, events):
    """Current observations only, latest event per eligible field. Not document approval."""
    if not context:
        return {"status": "Not reviewed", "recorded": 0, "eligible": 0}
    fields = context["fields"]
    latest = {}
    for event in events: # query ordered latest first
        if (event.get("evidence_key") != context["evidence_key"] or
                event.get("document_id") != context["document_id"] or event.get("field") not in fields):
            continue
        latest.setdefault(event["field"], event.get("outcome"))
    results = list(latest.values())
    recorded, eligible = len(results), len(fields)
    if "HR-reviewed text differs" in results:
        label = "Difference noted"
    elif "HR review unresolved" in results:
        label = "Clarification noted"
    elif not recorded:
        label = "Not reviewed"
    elif recorded < eligible:
        label = "Some field notes"
    else:
        label = "Field notes recorded"
    return {"status": label, "recorded": recorded, "eligible": eligible}
