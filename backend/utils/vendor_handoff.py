"""Deterministic handoff helpers. No AI verdicts or email transmission."""
import hashlib
import io
import json
import re
import zipfile
from backend.utils.category_classification import optional_manifest_counts

MAX_PACKAGE_BYTES = 50 * 1024 * 1024
MAX_REPORT_BYTES = 10 * 1024 * 1024
CHECK_STATES = ("Pending", "Requested", "Response received", "Needs clarification")
STAGES = ("Prepared", "Approved", "Handoff recorded", "Response received")

def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False).encode("utf-8")).hexdigest()

def safe_name(value):
    name = re.sub(r"[^A-Za-z0-9._-]", "_", str(value)).strip(".")
    return name[:100] or "document"

def build_manifest(case_id, bgv_type, vendor, run_id, docs, report, checks):
    return {
        "case_id": case_id, "bgv_type": bgv_type, "vendor": vendor,
        "workflow_run_id": run_id, "documents": sorted(docs, key=lambda d: d["document_id"]),
        "observations": {**{k: report.get(k) for k in (
            "total_documents", "analyzed_documents", "difference_count", "inspection_count",
            "missing_mandatory", "conditional_for_human_review")}, **optional_manifest_counts(report)},
        "checks": list(checks), "purpose": "Fictional test only; no verification decision."
    }

def validate_inventory(docs, report):
    if not docs:
        raise ValueError("No uploaded documents.")
    if report.get("missing_mandatory") != []:
        raise ValueError("Missing mandatory categories must be resolved first.")
    ids = [d["document_id"] for d in docs]
    reviewed = [d.get("document_id") for d in report.get("documents", [])]
    if (sorted(ids) != sorted(str(i) for i in reviewed)
            or report.get("analyzed_documents") != len(ids)
            or report.get("total_documents") != len(ids)):
        raise ValueError("Workflow report does not cover the current inventory; rerun it.")
    if sum(d["size_bytes"] for d in docs) > MAX_PACKAGE_BYTES:
        raise ValueError("Test package exceeds 50 MiB.")

def draft(manifest):
    from backend.utils.professional_email import professional_enabled,handoff_draft
    if professional_enabled():
        return handoff_draft(manifest)
    subject = "[BGV TEST] Vendor handoff — " + manifest["case_id"]
    labels = sorted({d["document_type"] for d in manifest["documents"]})
    body = "\n".join([
        "Fictional local prototype. No actual verification or candidate action requested.",
        "", "Dear test vendor team,", "", "Case: " + manifest["case_id"],
        "BGV type: " + str(manifest["bgv_type"]), "Vendor label: " + manifest["vendor"],
        "", "Requested verification categories (prototype):",
        *["- " + c for c in manifest["checks"]],
        "", "Uploaded document labels:", *["- " + label for label in labels],
        "", "Please simulate receipt and provide a fictional reference and response.",
        "Human review is required. This is not a clearance or an official Matrix template."
    ])
    return {"subject": subject, "body": body}

def package(manifest, load_bytes):
    if sum(d["size_bytes"] for d in manifest["documents"]) > MAX_PACKAGE_BYTES:
        raise ValueError("Test package exceeds 50 MiB.")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", "SYNTHETIC TEST ONLY. Do not share this archive externally.\n"
                   "No identity, suitability or verification decision is made.\n")
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        email = draft(manifest)
        z.writestr("email_draft.txt", email["subject"] + "\n\n" + email["body"])
        for idx, doc in enumerate(manifest["documents"], 1):
            data = load_bytes(doc["document_id"])
            if len(data) != doc["size_bytes"] or hashlib.sha256(data).hexdigest() != doc["sha256"]:
                raise ValueError("Document bytes changed; prepare a new handoff.")
            z.writestr(f"documents/{idx:03d}_{safe_name(doc['filename'])}", data)
    return out.getvalue()

def validate_report(data):
    if not data or len(data) > MAX_REPORT_BYTES or not data.startswith(b"%PDF-"):
        raise ValueError("Upload a fictional PDF report (maximum 10 MiB).")
    return hashlib.sha256(data).hexdigest()

def transition(stage, action):
    mapping = {("Prepared", "approve"): "Approved",
               ("Approved", "record_handoff"): "Handoff recorded",
               ("Handoff recorded", "record_response"): "Response received"}
    if (stage, action) not in mapping:
        raise ValueError("Action is not available at this stage.")
    return mapping[stage, action]
# PHASE11_1_INTEGRATION
