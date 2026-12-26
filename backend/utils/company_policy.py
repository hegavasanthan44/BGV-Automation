"""Versioned, local company-policy definitions. No candidate data or network calls."""
from backend.utils.company_collection import SCHEMAS
import copy
import json
import re
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[1] / "config" / "company_policies.json"
GROUPS = ("mandatory", "optional", "conditional")

def pending_check(name):
    return {"check_name": name, "ai_assessment": "Not Assessed", "vendor_status": "Pending", "vendor_comments": None}

def validate_checklists(checklist, checks):
    if not isinstance(checklist, dict) or set(checklist) != set(GROUPS):
        raise ValueError("A policy needs exactly three document categories.")
    labels = []
    for group in GROUPS:
        if not isinstance(checklist[group], list):
            raise ValueError("A document category must contain a list.")
        for name in checklist[group]:
            if not isinstance(name, str) or not name.strip() or len(name) > 150:
                raise ValueError("Invalid document label.")
            labels.append(name.casefold().strip())
    if not checklist["mandatory"] or len(labels) != len(set(labels)) or len(labels) > 40:
        raise ValueError("Missing, duplicate or excessive document labels.")
    if not isinstance(checks, list) or not checks:
        raise ValueError("At least one human verification category is required.")
    names = []
    for check in checks:
        name = check.get("check_name") if isinstance(check, dict) else None
        if not isinstance(name, str) or not name.strip() or len(name) > 150:
            raise ValueError("Invalid verification label.")
        names.append(name.strip().casefold())
    if len(names) != len(set(names)):
        raise ValueError("Duplicate verification categories.")

def load_profiles(legacy_docs, legacy_checks, path=CATALOG):
    """Materialize original PwC functions once per version; never reinterpret old cases."""
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Empty/invalid company policy catalog.")
    seen = set()
    pairs = set()
    result = []
    for definition in rows:
        p = copy.deepcopy(definition)
        for key in ("profile_id", "company_code", "company_name", "vendor_name", "workflow_type", "source"):
            if not isinstance(p.get(key), str) or not p[key].strip() or len(p[key]) > 150:
                raise ValueError("Invalid policy field " + key)
        if not re.fullmatch(r"[A-Za-z0-9-]{1,50}", p["profile_id"]) or not re.fullmatch("[A-Z0-9]{1,8}", p["company_code"]):
            raise ValueError("Invalid profile identifier or case prefix.")
        if type(p.get("policy_version")) is not int or p["policy_version"] < 1:
            raise ValueError("Invalid policy version.")
        pair = (p["company_code"], p["workflow_type"])
        if p["profile_id"] in seen or pair in pairs:
            raise ValueError("Catalog has duplicate profile or company/workflow pair.")
        seen.add(p["profile_id"]); pairs.add(pair)
        for key in ("requirements", "notes"):
            if not isinstance(p.get(key), list) or not p[key] or not all(isinstance(s, str) and s.strip() for s in p[key]):
                raise ValueError("Policy needs source notes and documented requirements.")
        if type(p.get("legacy_checklists")) is not bool or type(p.get("collection_ready")) is not bool:
            raise ValueError("Explicit policy flags are required.")
        if p["legacy_checklists"]:
            if p["company_code"] != "PWC" or p["vendor_name"] != "Matrix" or p["workflow_type"] not in ("Intermittent", "Full") or not p["collection_ready"]:
                raise ValueError("Only existing PwC collection may be enabled in Phase 12.")
            docs = copy.deepcopy(legacy_docs(p["workflow_type"]))
            checks = copy.deepcopy(legacy_checks(p["workflow_type"]))
        else:
            schema=p.get("form_schema")
            supported = SCHEMAS.get(p["profile_id"])
            if (p["workflow_type"] != "Standard" or
                (p["collection_ready"] and (not supported or schema != supported or p["policy_version"] != 2
                 or (schema == "adobe-v1" and (p["company_code"],p["vendor_name"]) != ("ADOBE","ScoutLogic"))
                 or (schema == "dell-v1" and (p["company_code"],p["vendor_name"]) != ("DELL","C-First")))) or
                (not p["collection_ready"] and schema is not None)):
                raise ValueError("Unsupported company collection policy.")
            docs = p.pop("document_checklist")
            checks = [pending_check(name) for name in p.pop("check_names")]
        validate_checklists(docs, checks)
        p["document_checklist"] = docs
        p["verification_checklist"] = checks
        result.append(p)
    return result

def metadata(snapshot, case_type, vendor):
    if snapshot is None:
        # Old PwC workflow is not a newly confirmed client/vendor mapping.
        return {"company_name": "Legacy PwC workflow" if case_type in ("Intermittent","Full") else "Unknown",
                "company_code": None, "vendor_name": vendor, "policy_version": None,
                "profile_id": None, "collection_ready": case_type in ("Intermittent","Full"),
                "requirements": [], "notes": ["Existing case and original checklists retained."]}
    return {"form_schema": snapshot.get("form_schema"), **{k: copy.deepcopy(snapshot[k]) for k in
            ("company_name","company_code","vendor_name","policy_version","profile_id",
             "collection_ready","requirements","notes","source")}}

PREVIEW_MESSAGE = "This case uses a locked preview policy. Create a new case using the current company policy; the previous draft is retained."
# PHASE13_INTEGRATION
