"""Read-only first-look indicators. Never set verification, HR, or hiring results."""
from collections import Counter

CURRENT_FIELD_VERSION = "15.0"
VISUAL_FIELD_VERSION = "15.1-gemini"
PALETTE = ("GREEN", "ORANGE", "RED", "—")


def document_first_look(doc, workflow_current):
    """Only current, readable and positively compared evidence may be green.

    Red is a material *observation*, not an assertion of fraud or a failed BGV.
    Unclear or historical evidence gets orange. Vendor state plays no role.
    """
    if not doc.get("has_review"):
        return "ORANGE", "Awaiting AI review", "No saved document analysis yet."
    if not workflow_current:
        return "ORANGE", "Review not current", "A fresh workflow is required; earlier observations remain available below."
    if doc.get("quality") != "Text available / inspect":
        return "ORANGE", "Needs attention", "Extraction is uncertain, incomplete, unreadable or historical."
    if doc.get("review_version") not in (CURRENT_FIELD_VERSION, VISUAL_FIELD_VERSION):
        return "ORANGE", "Needs attention", "Historical comparison rules; current field coverage is not established."
    category = doc.get("category_observation")
    if category == "Mismatch":
        return "RED", "Category mismatch", "The document content suggests a different document category. Inspect the original."
    if category != "Match — category only":
        return "ORANGE", "Needs attention", "The document category could not be established."
    if doc.get("differences", 0) > 0:
        return "RED", "Text difference", "One or more comparable fields differ from the saved form. Inspect both sources."
    if doc.get("not_comparable", 0) > 0:
        return "ORANGE", "Needs attention", "One or more fields are missing, unclear, conflicting or have no reference."
    # The Gemini-only upload preflight marks valid files "Review required"
    # until content is analyzed. A current, readable Gemini review resolves
    # that generic placeholder, not actual filename or upload exceptions.
    upload = doc.get("upload_check")
    visual_ready = (doc.get("provider") == "Gemini multimodal" and
                    doc.get("review_version") == VISUAL_FIELD_VERSION)
    if upload in ("Filename warning", "Mismatch", "Unreadable") or (upload == "Review required" and not visual_ready):
        return "ORANGE", "Needs attention", "The upload check flagged an issue that requires inspection."
    fields = doc.get("fields") or []
    matches = doc.get("matches", 0)
    # Zero differences is not positive evidence; do not green unscoped/empty comparisons.
    if not fields or matches <= 0 or matches != len(fields) or any(
        row.get("observation") != "Text match" or not str(row.get("form") or "").strip()
        or not str(row.get("document") or "").strip() for row in fields
    ):
        return "ORANGE", "Needs attention", "Comparable text coverage is absent or incomplete."
    return "GREEN", "Text consistent", "Category and all applicable compared text fields agree. Independent verification still required."


def checklist_rows(checklist, documents, workflow_current, package_current=False, upload_checks=()):
    """Use saved company checklist, not a hard-coded template.

    Keep multiple files separate, so a matching file cannot hide a mismatch.
    Unprovided optional items remain neutral; conditional applicability is unresolved.
    """
    if not isinstance(checklist, dict):
        checklist = {}
    docs = list(documents or [])
    groups = {}
    for doc in docs:
        groups.setdefault(doc.get("category"), []).append(doc)
    latest_upload = {}
    # Service supplies latest-first events; rejected files are not stored in inventory.
    for event in upload_checks or ():
        latest_upload.setdefault(event.get("expected"), event)
    rows = []
    seen = set()

    def add_slot(label, requirement):
        if not isinstance(label, str) or label in seen:
            return
        seen.add(label)
        current = groups.get(label, [])
        if not current:
            if requirement == "Optional":
                colour, status, reason = "—", "Not supplied", "Optional item not uploaded."
            elif requirement == "Conditional":
                colour, status, reason = "ORANGE", "Check applicability", "Recruiter must confirm whether this conditional item is required."
            else:
                colour, status, reason = "ORANGE", "Missing", "Mandatory document has not been received."
            last = latest_upload.get(label, {})
            if last.get("outcome") in ("Mismatch", "Unreadable"):
                reason += " Last upload rejected: " + last["outcome"].lower() + "."
            rows.append({"checklist_item": label, "requirement": requirement, "file": "—",
                         "document_id": None, "ai_review": colour, "status": status,
                         "reason": reason, "vendor_result": "Not assigned"})
            return
        for doc in current:
            colour, status, reason = document_first_look(doc, workflow_current)
            if requirement == "Outside current checklist" and colour == "GREEN":
                colour, status, reason = "ORANGE", "Needs attention", "File is outside the current company checklist."
            state = doc.get("vendor_state") or "Not assigned"
            if state != "Not assigned" and not package_current:
                state += " (historical)"
            rows.append({"checklist_item": label, "requirement": requirement,
                         "file": doc.get("filename") or "Unnamed file", "document_id": doc.get("document_id"),
                         "ai_review": colour, "status": status, "reason": reason, "vendor_result": state})

    for key, requirement in (("mandatory", "Mandatory"), ("conditional", "Conditional"), ("optional", "Optional")):
        labels = checklist.get(key) or []
        if isinstance(labels, list):
            for label in labels:
                add_slot(label, requirement)
    # Never silently hide an older file or a file outside the active checklist.
    for label in groups:
        add_slot(label, "Outside current checklist")
    return rows


def colour_counts(rows):
    counts = Counter(row["ai_review"] for row in rows)
    return {colour: counts[colour] for colour in PALETTE}
