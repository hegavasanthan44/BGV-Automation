"""Pure original-document sharing safeguards; independent of test mail and Gemini."""
import hashlib
import hmac
import io
import json
import os
import re
import zipfile
from base64 import urlsafe_b64encode
from backend.utils.role_email_policy import address
from backend.utils.vendor_handoff import MAX_PACKAGE_BYTES, safe_name, validate_inventory

MODE = "authorized_original"
ACTION = "original_vendor_prepare"

def configured_recipient(vendor, recipient):
    if os.getenv("BGV_ORIGINAL_VENDOR_ENABLED", "").strip().lower() != "true":
        return None
    try:
        routes = json.loads(os.getenv("BGV_ORIGINAL_VENDOR_RECIPIENTS", "{}"))
        if not isinstance(routes, dict):
            return None
        if not all(isinstance(k, str) and k.strip() and isinstance(v, list) and v
                   and all(isinstance(a, str) for a in v) for k, v in routes.items()):
            return None
        parsed = {k: {address(a) for a in v} for k, v in routes.items()}
        target = address(recipient)
        return target if target in parsed.get(vendor, set()) else None
    except (ValueError, TypeError, AttributeError):
        return None

def access_code(secret, cid, grant):
    if len(secret) < 32:
        raise ValueError("Initialize the agent link secret.")
    return urlsafe_b64encode(hmac.digest(secret, f"bgv-original-vendor-code:v1:{cid}:{grant}".encode(),
                                         "sha256")).decode().rstrip("=")

def code_digest(code):
    if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", code):
        return ""
    return hashlib.sha256(code.encode("ascii")).hexdigest()

def code_matches(code, expected):
    return bool(code_digest(code) and hmac.compare_digest(code_digest(code), expected or ""))

def verify_reviews(docs, report, reviews):
    validate_inventory(docs, report)
    ids = {d["document_id"] for d in docs}
    if set(reviews) != ids:
        raise ValueError("Current saved reviews do not cover every document.")
    if not all(r.get("provider") == "Gemini multimodal" and r.get("analysis_status") == "completed"
               for r in list(reviews.values()) + report["documents"]):
        raise ValueError("Complete direct Gemini analysis for every current document first.")

def reference_form(form):
    # Only case comparison/verification fields. Do not export consent, access,
    # contact credentials or arbitrary internal form keys.
    result = {k: form[k] for k in ("full_name", "date_of_birth", "current_address",
              "previous_addresses", "education_details", "employment_details") if k in form}
    data = form.get("company_data")
    if isinstance(data, dict):
        result["company_data"] = {k: data[k] for k in ("education", "permanent_address",
             "jobs", "periods", "no_previous_employment") if k in data}
    return result

def package(manifest, read):
    if manifest.get("sharing_mode") != MODE:
        raise ValueError("Wrong sharing mode.")
    if sum(d["size_bytes"] for d in manifest["documents"]) > MAX_PACKAGE_BYTES:
        raise ValueError("Package exceeds 50 MiB.")
    private = {k:v for k,v in manifest.items() if k not in ("form_digest", "reference_form", "hr_review")}
    private["hr_review"]=[{k:n[k] for k in ("document_id","field","outcome")} for n in manifest.get("hr_review",[])]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", "Confidential background verification documents. Authorized recipient only. "
                   "Use only for the agreed verification purpose. AI observations are not verification results. "
                   "Store securely and follow the organization's retention policy.\n")
        z.writestr("manifest.json", json.dumps(private, indent=2, ensure_ascii=False))
        z.writestr("candidate_reference_form.json", json.dumps(manifest["reference_form"], indent=2, ensure_ascii=False))
        for i, doc in enumerate(manifest["documents"], 1):
            data = read(doc["document_id"])
            if len(data) != doc["size_bytes"] or hashlib.sha256(data).hexdigest() != doc["sha256"]:
                raise ValueError("Document bytes changed. Access blocked.")
            z.writestr(f"documents/{i:03d}_{safe_name(doc['filename'])}", data)
    return out.getvalue()

def message(event, token):
    link = "http://127.0.0.1:8504/?mode=original&token=" + token
    if event == "vendor_invitation":
        subject = "Background Verification | Authorized Vendor Review"
        task = "An approved document package is ready for your independent verification. Please review the documents and record the verification results in the portal."
    elif event == "signed_report_request":
        subject = "Background Verification | Signed Report Request"
        task = "The verification checklist is complete. Please submit the signed background verification report for recruiter review."
    else:
        raise ValueError("Unexpected message event.")
    return subject, ("Dear Verification Team,\n\n" + task + "\n\n"
        "Access the local vendor portal on the authorized workstation:\n" + link +
        "\n\nObtain the separate access code directly from the authorized recruiter. "
        "Do not forward this link or share downloaded documents. If you were not expecting this request, "
        "contact the recruiter without opening the package.\n\nRegards,\nBGV Operations Team")
